---
phase: 20-python-3-14-minimum
plan: 03
subsystem: python-compat
tags: [strenum, shutil-onexc, python-3.14, dead-code-removal]

requires:
  - phase: 20-02
    provides: "the 3.14 annotation gate, which still passes after the Severity base-class swap"
provides:
  - "Severity as enum.StrEnum, its text pinned by tests/test_models.py::test_severity_text_is_its_value_everywhere"
  - "one shutil.rmtree(..., onexc=<callback>) call at every read-only-tolerant removal site of the package, scripts and test helpers"
affects: [20-04, 20-05]

actuals:
  tokens: 4200
  tasks: 3
  commits: 3
plan_head_before: 9b0bbc4fb7e83e2ad61a127a52ae37903913c80b
plan_head_after: 292110b321a7b396c0bd50ccca49ffc7b92d7a35

tech-stack:
  added: []
  patterns:
    - "Pin text behaviour of a swapped base class with a characterization test that passes on the old and the new class"

key-files:
  created: []
  modified:
    - kicad_lib_manager/collection.py
    - kicad_lib_manager/fsutil.py
    - kicad_lib_manager/models.py
    - kicad_lib_manager/importer/package.py
    - tests/test_models.py
    - scripts/catalog/wurth_to_catalog.py
    - scripts/split/build_tool_repo.py
    - scripts/split/cutover_collection.py
    - tests/test_split_export.py
    - tests/gitfixtures.py
    - tests/test_atomic_uat.py
    - tests/test_sexpr.py
    - tests/test_package_zip.py
    - tests/README.md

key-decisions:
  - "The compression.zstd ImportError guard of importer/package.py stays (a Python build without libzstd lacks the module); only its comment changed"
  - "The 3.11-syntax regex test of tests/test_sexpr.py and its opcode walker were deleted, not rewritten (orchestrator decision 2)"

requirements-completed: [PY-02]

coverage:
  - id: D1
    description: "Every rmtree site of the package, scripts and test helpers makes one onexc call; no version test or onerror keyword is left in kicad_lib_manager, scripts or tests (the version guard files excepted)"
    requirement: PY-02
    verification:
      - kind: unit
        ref: "tests/test_fsutil.py, tests/test_collection.py, tests/test_collection_git.py (--full), tests/test_split_export.py, tests/test_cutover_collection.py, tests/test_wurth_to_catalog.py (--full)"
        status: pass
    human_judgment: false
  - id: D2
    description: "Severity is a StrEnum with the same four members and values; str, format, f-string (with width), %s, str.format, json, repr, equality, hash, value lookup, pickle and join give the same results as before"
    requirement: PY-02
    verification:
      - kind: unit
        ref: "tests/test_models.py#test_severity_text_is_its_value_everywhere"
        status: pass
    human_judgment: false
  - id: D3
    description: "The 3.11-syntax regex test, the dead zipfile codec skip and its README bullet are gone; the skip count does not rise"
    requirement: PY-02
    verification:
      - kind: unit
        ref: "tests/test_sexpr.py, tests/test_package_zip.py (--full)"
        status: pass
    human_judgment: false

duration: 8min
completed: 2026-12-04
status: complete
---

# Phase 20 Plan 03: Remove the pre-3.14 branches Summary

**Every Python 3.10-3.13 branch is gone from the package, scripts and tests: one `onexc` rmtree call per site, `Severity(StrEnum)` with its text pinned by a characterization test, and the dead regex, codec-skip and README leftovers deleted.**

## Performance

- **Duration:** about 8 min of work plus the slow test runs
- **Completed:** 2026-12-04T20:45:00Z
- **Tasks:** 3 (tracer, then two auto)
- **Files modified:** 14 (accepted at plan check: mechanical removals)

## Accomplishments

- Sites changed: `collection._remove_tree`, `fsutil.remove_tree`, `wurth_to_catalog._remove_tree`, `build_tool_repo._clear`, `cutover_collection._remove_tree`, `gitfixtures.remove_tree`, `test_atomic_uat._remove_tree` (callbacks untouched); the `stuck` fake of `tests/test_split_export.py` takes only `onexc`; `import sys` dropped from `collection.py`, `cutover_collection.py` and `test_atomic_uat.py`.
- `Severity` is `class Severity(StrEnum)`; the `__str__` override and its comment are deleted, the `# Values equal the LogPanel.COLORS keys` comment and the four members are unchanged.
- Characterization: `test_severity_text_is_its_value_everywhere` (4 parametrized cases) was written and run first against the old `(str, Enum)` class: 17 passed in `tests/test_models.py`. After the swap it passes unchanged (same file, 17 passed), so the text is byte-for-byte the same.
- `importer/package.py`: the zstd import guard stays; its comment now says the module is optional (a build without libzstd lacks it) and that a damaged member raises `ZstdError`.
- Deleted from tests: the regex opcode walker and `test_sexpr_patterns_have_no_python_3_11_syntax`; the skip in `test_package_zip._codec` (now `return getattr(zipfile, name)`); the zipfile-feature bullet of `tests/README.md`.
- Tree-wide `git grep` for `version_info` (outside `_pyversion.py` and `tests/test_python_minimum.py`) and for `onerror` in `kicad_lib_manager`, `scripts`, `tests` finds nothing.

## Task Commits

1. **Task 1: tracer, package one path and Severity StrEnum** - `7724e59` (refactor)
2. **Task 2: scripts one rmtree call, split-export fake** - `2d80f32` (refactor)
3. **Task 3: test helpers and tests** - `292110b` (refactor)

Tracer feedback gate: the tracer's `<verify>` is automated only, so it was re-run end to end after the commit (300 passed, plus `tests/test_collection_git.py --full`: 4 passed), then expansion continued.

## Verification

- Task 1 command: 300 passed (`-n 0`), `test_collection_git.py --full`: 4 passed.
- Task 2 command (`--full`): 72 passed.
- Task 3 command (`--full`): 271 passed, 3 corpus tests deselected.
- Quick gate `pytest -x -q --tb=short`: 6409 passed, 4 skipped (3 symlink-privilege skips of this Windows account and the real-KiCad-config corpus skip), 43 corpus tests deselected, 111 s. Before the plan (20-02): 6406 passed, 4 skipped. The +3 net is the 4 Severity cases added and the one regex test deleted; skips did not rise.
- CRLF kept in every touched file (CR count equals line count, `git ls-files --eol` shows crlf); `scripts/catalog/wurth_to_catalog.py` stays LF; `git diff --stat` showed a few lines per file.
- `scripts/prepublish_scan.py --tree` on the changed files before each commit: clean.

## Decisions Made

- Orchestrator decision 2 followed: the regex opcode helper and its test are deleted rather than kept for 3.14.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## Known Stubs

None.

## Self-Check: PASSED

- All 14 modified files exist; commits `7724e59`, `2d80f32` and `292110b` are ancestors of HEAD; the three task commands and the quick gate pass.

---
*Phase: 20-python-3-14-minimum*
*Completed: 2026-12-04*
