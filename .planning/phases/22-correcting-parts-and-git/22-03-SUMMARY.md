---
phase: 22-correcting-parts-and-git
plan: 03
subsystem: ui
tags: [counts, plain-language, selftest, catalog, pyside6, pytest]

requires:
  - phase: 22-01
    provides: kicad_lib_manager/counts.py (plural, library_count, library_list, library_sentence, library_counts, names)
provides:
  - the scan-finished line and the pre-select line of the main window in the number's form
  - the compiled app's self check pins `Found 1 symbol library, 1 footprint library.` and reports any other Found line
  - every catalog text that counts libraries (Details row, Add preview, folder row, results, log lines) in the number's form
  - table_generator.library_counts, catalog_pages.leave_counts and catalog_pages.kind_count delegating to counts.py (one counting implementation)
  - catalog.ops.clash_sentence and catalog_dialog.in_your_scan (the two sentences that carry a verb with the count)
affects: [22-23, release-build, selftest]

actuals:
  tokens: 14000
  tasks: 2
  commits: 2

tech-stack:
  added: []
  patterns:
    - "A count is written by counts.py only; a sentence with a verb picks the verb from the same number (is / are, has / have)"
    - "The self check reads the message part of a log line (after the [HH:MM:SS] stamp) and prefix-matches `Found `"

key-files:
  created: []
  modified:
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/selftest.py
    - kicad_lib_manager/table_generator.py
    - kicad_lib_manager/catalog/ops.py
    - kicad_lib_manager/widgets/catalog_dialog.py
    - kicad_lib_manager/widgets/catalog_pages.py
    - tests/test_selftest.py
    - tests/test_main_window.py
    - tests/test_counts.py
    - tests/test_layering.py
    - tests/test_catalog_layering.py
    - tests/test_catalog_dialog.py
    - tests/test_catalog_dialog_add.py
    - tests/test_catalog_dialog_update.py
    - tests/test_catalog_names.py
    - tests/test_catalog_ops.py
    - tests/test_catalog_ops_git.py
    - tests/test_catalog_ops_update.py
    - tests/test_catalog_pages.py
    - tests/test_main_window_catalog_jobs.py

key-decisions:
  - "The result sentence of an Add or Reinstall reads `{libraries} is / are in your scan`: `1 symbol library is in your scan` when exactly one library is named (combined form), else the sentence form with `are`"
  - "Generic library counts that were not symbol/footprint pairs (`1 libraries added`, `removed 1 libraries`, `1 libraries of X have the same name`) also use counts.plural, so no window or log line writes `1 libraries`"
  - "The old helpers keep their names and signatures and return the counts.py result; the dead FOLDER_ROW_TEXT constant is gone"

patterns-established:
  - "One sentence builder per verb-carrying count (clash_sentence in catalog.ops, shared by the catalog log line and the main window's follow-up line)"

requirements-completed: [GIT-01]

coverage:
  - id: D1
    description: "The scan-finished line reads `Found 1 symbol library, 1 footprint library.` (singular, plural and zero forms) and the pre-select line reads `Selected 1 footprint library linked to the pre-selected symbols`"
    requirement: "GIT-01"
    verification:
      - kind: unit
        ref: "tests/test_main_window.py#test_scan_finished_line_is_in_the_numbers_form"
        status: pass
      - kind: unit
        ref: "tests/test_main_window.py#test_preselect_line_is_in_the_numbers_form"
        status: pass
    human_judgment: false
  - id: D2
    description: "The self check of the compiled app pins the new line, names any other Found line and says so when there is none"
    requirement: "GIT-01"
    verification:
      - kind: unit
        ref: "tests/test_selftest.py#test_check_scan_accepts_the_numbers_form"
        status: pass
      - kind: unit
        ref: "tests/test_selftest.py#test_check_scan_names_any_other_found_line"
        status: pass
      - kind: integration
        ref: "env/Scripts/python.exe kicad_lib_manager.py --selftest (offscreen): selftest passed: 9 checks"
        status: pass
    human_judgment: false
  - id: D3
    description: "Every catalog text that counts libraries uses the number's form, one counting helper behind table_generator.library_counts, leave_counts and kind_count"
    requirement: "GIT-01"
    verification:
      - kind: unit
        ref: "tests/test_counts.py#test_the_older_helpers_keep_their_forms"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_dialog_add.py#test_in_your_scan_follows_the_number"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_ops.py#test_clash_sentence_follows_the_number"
        status: pass
    human_judgment: false

duration: 25min
completed: 2026-12-07
status: complete
commits: 2
plan_head_before: cb59faf6c234401151ccc9d84c4b05c9296e1481
plan_head_after: 3fd1b237b85c7382ba9f38b85dc0a17239531892
---

# Phase 22 Plan 03: Counts in the Number's Form Summary

**Every count of libraries the app prints (scan line, pre-select line, the compiled app's self check, the catalog's Details row, Add preview, results and log lines) now reads `1 symbol library, 1 footprint library`, from the one counts.py helper.**

## Performance

- **Duration:** about 25 min
- **Started:** 2026-12-07T15:00Z
- **Completed:** 2026-12-07T15:25Z
- **Tasks:** 2
- **Files modified:** 20

## Accomplishments

- Nit 1 of the 21-14 hand test is closed: `Found 1 symbol library, 1 footprint library.` / `Found 2 symbol libraries, 3 footprint libraries.` / `Found 0 symbol libraries, 0 footprint libraries.`, and `Selected 1 footprint library linked to the pre-selected symbols`.
- `selftest._check_scan` pins the new line and, for any other line whose message part starts with `Found `, puts that line in the failure text (the stamp is stripped with a regex, so a future wording still shows). Run from source (offscreen): `selftest passed: 9 checks`. The real compiled run is plan 22-23.
- One counting implementation: `table_generator.library_counts`, `table_generator._kind_count`, `catalog_pages.leave_counts` and `catalog_pages.kind_count` return the counts.py results; names, signatures and callers are untouched.
- Catalog: Details `Libraries` row and the folder row use `library_list`, the Downloaded line `library_sentence`, the Added / Reinstalled results `in_your_scan`, the ops log lines `library_list`.

## Task Commits

1. **Task 1 (tracer): scan lines and self check** - `e8cf84f` (feat)
2. **Task 2: catalog texts and the older helpers** - `3fd1b23` (feat)

The tracer gate (auto, end-of-phase mode, automated-only verify) was the re-run of `tests/test_selftest.py` plus `kicad_lib_manager.py --selftest` after Task 1: both green before Task 2 started.

## Tests Run

- Task 1: `tests/test_selftest.py tests/test_main_window.py tests/test_layering.py` (155 passed); `--selftest` offscreen: `selftest passed: 9 checks`.
- Task 2 and the touched modules with `--full` (slow modules included): 17 modules, 740 passed.
- Quick gate (`pytest -x -q`): 6919 passed, 4 skipped (three symlink privilege skips, one real-KiCad-config skip), 43 corpus deselected.

## Pins Moved

- tests/test_main_window.py:953 now `Found 0 symbol libraries, 0 footprint libraries.`; new parametrised tests for the Found and pre-select lines.
- tests/test_catalog_dialog.py (Details row), test_catalog_dialog_add.py (Downloaded, Added, Reinstalled, log lines; the fake of ops builds its line with `counts.library_list`), test_catalog_names.py:116, test_catalog_ops.py:99 and 541, test_catalog_pages.py:442, 445, 776.
- tests/test_counts.py: the comparison with the old table_generator helper (it would have compared a function with itself) is now a table of fixed strings that also runs `table_generator.library_counts` and `catalog_pages.leave_counts` over it; the pairs of kind_count and library_count are checked.
- tests/test_layering.py `ALLOWED["table_generator"]` and tests/test_catalog_layering.py `ALLOWED["catalog.ops"]` gain `counts`. tests/test_write_tables.py:503-510 passed unchanged.
- Beyond the plan's list (see deviation 1): test_catalog_dialog_update.py (the fake of ops and the pin `removed 1 library`), test_catalog_ops_git.py:117, test_catalog_ops_update.py:240 and 242, test_main_window_catalog_jobs.py:242 and 504 (the clash line).

## Decisions Made

See key-decisions. `are in your scan` becomes `is in your scan` only for a single library, written in the combined form (`1 symbol library is in your scan`), not `1 symbol library and 0 footprint libraries is`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical] Other texts that wrote `1 libraries`**
- **Found during:** Task 2 (grep for `\b1 (symbol |footprint )?libraries`)
- **Issue:** the plan's grep recipe covers `symbol librar` and `footprint librar` only, but the Update result and log (`1 libraries added`, `removed 1 libraries`) and the clash sentence (`1 libraries of X have the same name as libraries you already have and start unticked`, in ops and in the main window's own follow-up line) also printed `1 libraries`, against the plan's done criterion (no window or log line writes `1 libraries`).
- **Fix:** `counts.plural` in `catalog/ops.py` and `RESULT_UPDATED`; new `ops.clash_sentence` (singular `1 library of X has the same name as a library you already have and starts unticked: A.`) used by `_clash_warning` and by the main window (`_CLASH_LINE` removed). The tail `Projects that use them lose those parts.` stays.
- **Files modified:** kicad_lib_manager/catalog/ops.py, widgets/catalog_dialog.py, main_window.py, and the test files named under "Pins Moved", beyond files_modified of the plan.
- **Verification:** the 17 modules with `--full`, the quick gate.
- **Commit:** 3fd1b23

**2. [Naming] Local variables named `counts` renamed**
- **Issue:** `from . import counts` would be shadowed by locals named `counts` in `catalog/ops.py`, `widgets/catalog_dialog.py` and `main_window.py`; they became `listed`, `kept` and `written_counts`. No behaviour change.
- **Commit:** e8cf84f, 3fd1b23

**3. [Edge] leave_counts(0, 0)**
- `catalog_pages.leave_counts(0, 0)` used to read `0 footprint libraries` and now reads `0 symbol and 0 footprint libraries` (the counts.py form). The Remove page is never built with nothing leaving, so no window shows it; recorded because the plan said the results stay.

**Total deviations:** 3 (1 Rule 2, 2 notes). **Impact:** wider text coverage than the plan's recipe, no change in what is counted.

## Issues Encountered

None. One test fake (test_catalog_dialog_update.py) emitted the old ops wording and was brought to the new one (counts.plural) so the fake stays faithful.

## Next Phase Readiness

- Plan 22-23 runs the real build; its compiled `--selftest` now expects `Found 1 symbol library, 1 footprint library.`.
- Later plans that print a count of libraries must use counts.py; the verb-carrying sentences have builders (`catalog.ops.clash_sentence`, `catalog_dialog.in_your_scan`). `tests/test_plain_language.py` was not extended (these modules hold no Git text).
- `table_generator` and `catalog.ops` may import `counts` (layering tests updated); the widgets modules import it freely (no allow-list for widgets).

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

- selftest.py, counts imports, tests present; commits e8cf84f and 3fd1b23 are on main.
