---
phase: 17-library-catalog
plan: 29
subsystem: catalog
tags: [curated-list, test-migration, call-time-defaults, D-44]

requires:
  - phase: 17-library-catalog
    provides: "17-18 curated list (Wurth, SparkFun) and the add-on list reader; 17-25 status rows with listings; 17-28 KiCad-way install"
provides:
  - "tests/catalogfixtures.py: SAMPLE_CURATED (the old curated SparkFun entry, values unchanged), WURTH, use_sample_curated(monkeypatch, *entries)"
  - "call-time curated defaults: names.display_name, names.source_names, status.row_statuses and CatalogServices.curated take None for catalog.curated.CURATED as it is when they run"
  - "CURATED holds Wurth Elektronik only; SparkFun is listed from KiCad's add-on list like any library of that list (D-44)"
affects: [17-30, 17-31, 17-32, 17-33, 17-34, 17-35, 17-36, 17-37, 17-38]

actuals:
  tokens: 8600
  tasks: 3
  commits: 5
plan_head_before: 4429ab288bb60fcbb5437e22ceecb0394090af36
plan_head_after: b92ea22c2cd84108677e9d0658dd4791b0cacd62
commits: 5

tech-stack:
  added: []
  patterns:
    - "a readable default that can change is None in the signature and resolved inside the function (never bound at import)"
    - "a test replaces the curated list through catalogfixtures.use_sample_curated (monkeypatch of catalog.curated.CURATED); the sample entry keeps its old values so test data and names stay valid"

key-files:
  created: []
  modified:
    - kicad_lib_manager/catalog/curated.py
    - kicad_lib_manager/catalog/names.py
    - kicad_lib_manager/catalog/status.py
    - kicad_lib_manager/widgets/catalog_dialog.py
    - tests/catalogfixtures.py
    - tests/test_catalog_curated.py
    - tests/test_catalog_status.py
    - tests/test_catalog_names.py
    - tests/test_catalog_ops.py
    - tests/test_catalog_dialog.py
    - tests/test_catalog_dialog_add.py
    - tests/test_catalog_dialog_update.py
    - tests/test_catalog_dialog_geometry.py
    - tests/test_catalog_pages.py
    - tests/test_main_window_catalog.py
    - tests/test_third_party_sources.py

key-decisions:
  - "D-44 order kept inside one plan: call-time defaults and the sample first, the nine other test modules moved next, the SparkFun entry deleted last, the quick run green after"
  - "CatalogServices.curated is None by default and the window resolves it to curated_list.CURATED when it asks for the rows, so a fake row_statuses still receives a tuple"
  - "test_third_party_sources.py reads only the Wurth entry; it takes the autouse sample fixture anyway because the plan's whole-folder gate keys on the word SparkFun plus curated_by_id, and a module that names the word and reads the list is covered the same way"

requirements-completed: [CAT-09, CAT-01, CAT-10]

coverage:
  - id: D1
    description: "A test can swap the curated list in one call and the replacement reaches names, status and the catalog window; with a list that lacks SparkFun none of them knows it"
    requirement: CAT-01
    verification:
      - kind: unit
        ref: "tests/test_catalog_curated.py#test_use_sample_curated_reaches_every_reader"
        status: pass
    human_judgment: false
  - id: D2
    description: "The sample curated entry has exactly the values the SparkFun entry had (address, branch, CC-BY-4.0, 69 / 310 MB, variable, 30 and 21 libraries, licence page)"
    requirement: CAT-09
    verification:
      - kind: unit
        ref: "tests/test_catalog_curated.py#test_sample_is_the_old_entry"
        status: pass
    human_judgment: false
  - id: D3
    description: "Nine further test modules (names, ops, four dialog modules, pages, main window catalog, third-party sources) and the status tests get SparkFun from the sample, no assertion changing meaning"
    requirement: CAT-01
    verification:
      - kind: unit
        ref: "env/Scripts/python.exe -m pytest tests/test_catalog_names.py tests/test_catalog_ops.py tests/test_catalog_dialog.py tests/test_catalog_dialog_add.py tests/test_catalog_dialog_update.py tests/test_catalog_dialog_geometry.py tests/test_catalog_pages.py tests/test_main_window_catalog.py tests/test_third_party_sources.py -n 0 (336 passed)"
        status: pass
    human_judgment: false
  - id: D4
    description: "CURATED holds Wurth Elektronik only, curated_by_id('SparkFun') is None, and SparkFun is listed by KiCad's add-on list under com.github.sparkfun.SparkFun-KiCad-Libraries with a repository no curated entry holds"
    requirement: CAT-09
    verification:
      - kind: unit
        ref: "tests/test_catalog_curated.py#test_curated_is_wurth_only"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_curated.py#test_sparkfun_comes_from_kicads_list"
        status: pass
    human_judgment: false
  - id: D5
    description: "The whole quick parallel run and the slow catalog modules stay green after the entry is deleted"
    requirement: CAT-10
    verification:
      - kind: other
        ref: "env/Scripts/python.exe -m pytest -q (5415 passed, 3 skipped); pytest --full on the slow catalog modules (317 passed)"
        status: pass
    human_judgment: false

duration: 9min
completed: 2026-11-30
status: complete
---

# Phase 17 Plan 29: SparkFun leaves the curated list Summary

**The app's own curated list is Wurth Elektronik only: the curated list is read when a function runs (names, status, the catalog window), ten test modules took the old SparkFun entry as SAMPLE_CURATED first, and only then was the entry deleted, with the quick run green after.**

## Performance

- **Duration:** 9 min
- **Started:** 2026-11-30T14:41:19Z
- **Completed:** 2026-11-30T14:50:36Z
- **Tasks:** 3
- **Files modified:** 16

## Accomplishments

- `display_name`, `source_names`, `row_statuses` and `CatalogServices.curated` take `None` and resolve `catalog.curated.CURATED` when they run, so a replaced list reaches every reader (`ops` and the main window already read it at call time).
- `tests/catalogfixtures.py` holds `SAMPLE_CURATED` (the SparkFun entry with its values unchanged), `WURTH` and `use_sample_curated(monkeypatch, *entries)`.
- Migration first (D-44): `tests/test_catalog_status.py` in Task 1, the nine modules of Task 2 (`test_catalog_names`, `test_catalog_ops`, `test_catalog_dialog`, `test_catalog_dialog_add`, `test_catalog_dialog_update`, `test_catalog_dialog_geometry`, `test_catalog_pages`, `test_main_window_catalog`, `test_third_party_sources`) take SparkFun from the sample through an autouse `_sample_curated` fixture.
- `CURATED` is Wurth only; the module docstring cites D-44 and says SparkFun is installed the KiCad way. `test_curated_is_wurth_only` and `test_sparkfun_comes_from_kicads_list` pin it, and the catalog-rule test also runs over the sample so the sample stays a valid curated entry.

## Task Commits

1. **Task 1: tracer, call-time defaults and sample**
   - `a9f2304` test (RED: the row's curated entry was the import-time one, not the replaced list)
   - `ab09809` feat (GREEN: call-time defaults, status tests on the sample)
2. **Task 2: nine modules onto the sample** - `3e5c579` test
3. **Task 3: entry leaves CURATED**
   - `170117d` test (RED: `test_curated_is_wurth_only` saw two entries, `test_sparkfun_comes_from_kicads_list` saw SparkFun curated)
   - `b92ea22` feat (GREEN: entry deleted, docstring rewritten)

**Plan metadata:** the docs commit that holds this SUMMARY, STATE.md and ROADMAP.md.

## Files Created/Modified

- `kicad_lib_manager/catalog/curated.py` - SparkFun entry deleted, docstring cites D-44
- `kicad_lib_manager/catalog/names.py`, `status.py`, `kicad_lib_manager/widgets/catalog_dialog.py` - call-time curated defaults
- `tests/catalogfixtures.py` - `SAMPLE_CURATED`, `WURTH`, `use_sample_curated`
- `tests/test_catalog_curated.py` - tests of the new list and the sample; tests that asserted SparkFun's values or place in CURATED moved to the sample or to Wurth
- the ten migrated modules listed above

## Decisions Made

See `key-decisions`. No module besides those named in the plan needed the Task 3 treatment: the whole quick run was green right after the entry was deleted.

## Deviations from Plan

None - plan executed exactly as written. Two notes that are not deviations:

- `tests/test_third_party_sources.py` reads only Wurth's entry (its corpus test) and names SparkFun only as text. It still takes the autouse sample fixture, as Task 2's whole-folder gate requires, at no cost to the test.
- The RED of Task 1 is a single test that fails on the planned assertion (the status row's curated entry is the import-time entry, not the replaced one); the second test of the pair passed from the start because the sample is only data.

**Total deviations:** 0.

## Issues Encountered

None.

## Known Stubs

None.

## Deferred (for later plans)

- `kicad_lib_manager/widgets/help_dialog.py` still says the app's own list holds "Wurth Elektronik, SparkFun and a few more" (lines near 575 and 634) and uses SparkFun as the example of a curated library. Plan 17-37 touches the User Guide and is the place to reword it. `CLAUDE.md` ("the curated libraries (Wurth Elektronik and SparkFun)") says the same.

## TDD Gate Compliance

Tasks 1 and 3 each have a `test(17-29)` commit followed by a `feat(17-29)` commit (RED `a9f2304` -> GREEN `ab09809`; RED `170117d` -> GREEN `b92ea22`). The plan is `type: execute`, so no plan-level gate applies.

- RED, Task 1: `tests/test_catalog_curated.py::test_use_sample_curated_reaches_every_reader` failed on `rows["SparkFun"].curated is SAMPLE_CURATED` (the row came from the import-time default). Semantic assessment: the target ran and failed on the planned behavior.
- RED, Task 3: `test_curated_is_wurth_only` failed on `len(CURATED) == 1` (2 == 1); `test_sparkfun_comes_from_kicads_list` failed on `repo_key(found.url) not in curated_keys`. Both on the planned assertions.

## Next Phase Readiness

Every later plan tests against the final curated list; a test that needs a second curated library takes `use_sample_curated`. No blockers.

## Self-Check: PASSED

- created/changed files exist; commits `a9f2304`, `ab09809`, `3e5c579`, `170117d`, `b92ea22` are ancestors of HEAD
- acceptance criteria of the three tasks re-run: all pass; quick run 5415 passed, 3 skipped; slow catalog modules 317 passed

---
*Phase: 17-library-catalog*
*Completed: 2026-11-30*
