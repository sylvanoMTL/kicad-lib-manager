---
phase: 18-project-local-table-model
plan: 01
subsystem: table-generation
tags: [kicad-project, lib-table, lock-file, pyside6, pytest]

requires:
  - phase: 17-library-catalog
    provides: scratch-aware KiCad config lookup, kicad_running_strict, Issue/Severity refusal pattern
provides:
  - kicad_project module (resolver, global-folder test, shared check_write, lock judgement)
  - write_project_tables / WriteResult / library_counts in table_generator
  - kicad_global_folders in library_scanner
  - Generate Tables writing the picked KiCad project's lists, naming the project in the log
  - make_project test fixture and a stubbed process list adopted by the six Generate window fixtures
affects: [18-02, 18-03, 18-04, 18-05, 18-06, 18-07, 18-08]

actuals:
  tokens: 19300
  tasks: 2
  commits: 2
plan_head_before: 1fafbe49cdab45c970212d44f0d15629e6d021e5
plan_head_after: df528d02d0f4047e2a249c9b4d815600a683a4a7
commits: 2

tech-stack:
  added: []
  patterns:
    - "One shared check returns a WriteCheck(state, Issue|None); callers only show the Issue"
    - "Process list injected as a module attribute (process_check) looked up at call time, stubbed autouse in tests"

key-files:
  created:
    - kicad_lib_manager/kicad_project.py
    - tests/test_kicad_project.py
    - tests/test_main_window_project.py
  modified:
    - kicad_lib_manager/table_generator.py
    - kicad_lib_manager/library_scanner.py
    - kicad_lib_manager/main_window.py
    - tests/conftest.py
    - tests/test_write_tables.py
    - tests/test_main_window.py
    - tests/test_main_window_migration.py
    - tests/test_checkout_warning.py
    - tests/test_main_window_addons.py
    - tests/test_main_window_catalog_jobs.py
    - tests/test_main_window_root.py

key-decisions:
  - "A readable lock of another user or host refuses even when another lock in the folder is unreadable (the definite answer wins over the fallback to the process list)"
  - "A blank user name (getpass failed) never matches a lock, so the lock counts as open elsewhere: a false refusal, never a false go-ahead"
  - "The Generate refusal reuses the codes generate.no_destination / destination_missing / nothing_selected and adds generate.global_folder, not_a_project, several_projects, project_open, project_open_unknown"
  - "_generate_outcome (migration Result view) treats project_open and project_open_unknown as warnings so a refused migration Generate shows its sentence instead of 'Library tables checked'"

patterns-established:
  - "resolve(text, global_folders) is the only place that turns box text into a project judgement"
  - "The lock file is read-only to the app: lstat first, never follow, 4 KiB cap, never write/rename/delete"

requirements-completed: []

coverage:
  - id: D1
    description: "Generate Tables writes sym-lib-table and fp-lib-table into the picked KiCad project's folder (a folder with one .kicad_pro, or the .kicad_pro path) with unchanged ${KICAD_LIB_GITHUB} rows"
    requirement: TBL-03
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_generate_writes_the_picked_project"
        status: pass
    human_judgment: false
  - id: D2
    description: "KiCad's global settings folder (every version folder, KICAD_CONFIG_HOME, links, kicad_common.json rule) is refused with the global-lists sentence and its bytes and times are unchanged"
    requirement: TBL-03
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_generate_refuses_kicads_global_folder"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_project.py#test_global_folder_through_a_link"
        status: pass
    human_judgment: false
  - id: D3
    description: "The check order (no scan, empty, missing, global, not a project, several, nothing ticked, project open) stops at the first failure with one log line each and nothing written"
    requirement: TBL-03
    verification:
      - kind: unit
        ref: "tests/test_kicad_project.py#test_check_write_order_and_texts"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_generate_refuses_a_folder_without_a_project"
        status: pass
    human_judgment: false
  - id: D4
    description: "Lock judgement follows the seven-row table; a lock entry that is not a regular file is never followed and counts as unreadable; the lock is never touched"
    requirement: TBL-03
    verification:
      - kind: unit
        ref: "tests/test_kicad_project.py#test_lock_row1_no_lock_reads_no_process_list"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_project.py#test_lock_entry_that_is_not_a_file"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_generate_refuses_an_open_project"
        status: pass
    human_judgment: false
  - id: D5
    description: "The Generate log names the project: 'Generating the library lists of {Name} (...)...' then 'Wrote the library lists of {Name}: ...' or the already-up-to-date line"
    requirement: TBL-06
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_generate_writes_the_picked_project"
        status: pass
    human_judgment: false
  - id: D6
    description: "Real KiCad 10 behaviour: a project open in KiCad, a stale lock, and a project list KiCad reads at its next open"
    verification: []
    human_judgment: true
    rationale: "Needs a real KiCad 10 on the owner's machine; the owner check of plan 18-08 covers it"

duration: 11min
completed: 2026-12-01
status: complete
---

# Phase 18 Plan 01: Project-Local Tables, Tracer Summary

**Generate Tables now writes the library lists of the KiCad project in the Destination box (one shared `check_write` over a Qt-free `kicad_project` module), refuses KiCad's global settings folder, a folder with no or several `.kicad_pro`, and a project KiCad has open, and names the project in its first and last log lines.**

## Performance

- **Duration:** 11 min
- **Started:** 2026-12-01T16:22:24Z
- **Completed:** 2026-12-01T16:34:00Z
- **Tasks:** 2 (a tracer and one auto task)
- **Files modified:** 14 (3 created, 11 modified)

## Accomplishments

- `kicad_lib_manager/kicad_project.py` (new, Qt-free, LF): `ProjectState`, `resolve`, `list_projects`, `is_global_folder` (content rule plus `os.path.samefile`), `check_write` returning `WriteCheck(state, issue)`, `lock_files`, `read_lock`, `judge_lock`, `process_check`, `current_user`, `current_hosts` and every refusal sentence of the UI-SPEC.
- `table_generator.write_project_tables` returns a `WriteResult` (issues, `sym_written`, `fp_written`, `changed`, `failed`); `write_tables` is now a thin wrapper returning its issues; `library_counts` gives the plural-aware counts; `MergeResult.written` carries the nicknames.
- `library_scanner.kicad_global_folders(base)` lists every version folder of the scratch-aware KiCad config base plus the versions of `KICAD_CONFIG_HOME` when it names another folder.
- `MainWindow._on_generate` runs `kicad_project.check_write` before any write; a refusal is logged at its own level, writes nothing, makes no backup and asks no path-variable question.
- The six window fixtures that run Generate adopted the `make_project` conftest fixture; an autouse `_no_process_list` stub keeps every test off the real process list.

## Refusal order and texts

The checks stop at the first failure, each one log line: no scan (existing line); box empty (`generate.no_destination`, warning); folder missing (`generate.destination_missing`, error); KiCad's global folder (`generate.global_folder`, error); no `.kicad_pro` (`generate.not_a_project`, error); several `.kicad_pro` (`generate.several_projects`, error, stems capped at 5); nothing ticked (`generate.nothing_selected`, warning, "No libraries selected."); project open (`generate.project_open`, warning) or cannot be judged (`generate.project_open_unknown`, warning). Texts are the UI-SPEC Refusals table verbatim (constants in `kicad_project.py`; the global-lists and missing-folder sentences live in `table_generator.py` and are imported, one source each).

## Lock rows and their tests

| Row | Case | Test |
|-----|------|------|
| 1 | no lock file, process list never read | `test_lock_row1_no_lock_reads_no_process_list` |
| 2 | unreadable lock (over 4 KiB, a folder named like a lock) | `test_lock_row2_unreadable_lock` |
| 3 | malformed lock (not JSON, missing field, non-string, not UTF-8) | `test_lock_row3_malformed_lock` |
| 4 | other user or host, process list not read | `test_lock_row4_other_owner` |
| 5 | this user and host, KiCad running | `test_lock_row5_mine_and_kicad_running` |
| 6 | this user and host, KiCad closed (stale lock, left in place) | `test_lock_row6_mine_and_kicad_closed` |
| 7 | this user and host, process list unreadable | `test_lock_row7_mine_and_process_list_unreadable` |
| - | entry that is not a regular file | `test_lock_entry_that_is_not_a_file`, `test_lock_entry_that_is_a_symlink`, `test_lock_entry_that_is_a_junction` |

## Link tests on this machine

The junction tests (`test_lock_entry_that_is_a_junction`, `test_global_folder_through_a_link`) run here: `_winapi.CreateJunction` works without a privilege. The symlink test (`test_lock_entry_that_is_a_symlink`) is skipped with its stated reason on this machine (`WinError 1314`, no symlink privilege); the quick run has 4 skips in total (budget 10).

## Fixtures that adopted make_project

`make_window` in `tests/test_main_window.py`, `tests/test_checkout_warning.py`, `tests/test_main_window_addons.py` and `tests/test_main_window_migration.py`; the `harness` of `tests/test_main_window_catalog_jobs.py`; `make_root_window` of `tests/test_main_window_root.py` (plus `make_project(b)` in the one test that switches folder and then Generates). `tests/test_main_window_import.py` adopts it in 18-02, `tests/test_main_window_chooser.py` in 18-04.

## Interim state (recorded on purpose)

Until plan 18-02 (the next wave), Install Part's Library tables step keeps its own two checks (blank box, missing folder, with the old texts `No destination folder set; library tables not changed` and `Destination folder does not exist: ...`), and the table writers (`write_tables`, `add_library_entries`) have no `kicad_common.json` guard. 18-02 moves Install Part onto `check_write` and adds the writer guard, the layering entry and the docs. Until then Install Part could still write into KiCad's global folder if the Destination box names it (threat T-18-27, accepted for one wave).

## Task Commits

1. **Task 1: Tracer, Generate writes the picked project through the shared check** - `d37ed8a` (feat)
2. **Task 2: The lock judgement of D-05** - `df528d0` (feat)

**Plan metadata:** recorded in the docs commit that follows this summary.

## Files Created/Modified

- `kicad_lib_manager/kicad_project.py` - resolver, shared check, lock judgement, refusal sentences
- `kicad_lib_manager/table_generator.py` - `WriteResult`, `write_project_tables`, `library_counts`, shared sentence constants, `MergeResult.written`
- `kicad_lib_manager/library_scanner.py` - `_config_base`, `kicad_global_folders`
- `kicad_lib_manager/main_window.py` - `_on_generate` through `check_write`, `_global_folders`, outcome warning codes
- `tests/conftest.py` - `make_project`, autouse `_no_process_list`
- `tests/test_kicad_project.py`, `tests/test_main_window_project.py`, `tests/test_write_tables.py` - new and extended tests
- Six window test modules - fixture adoption and the pinned sentences updated

## Decisions Made

- A readable other-owner lock wins over an unreadable sibling lock (safer refusal), a blank user name never matches a lock, and `_generate_outcome` shows the new open-project warnings (see frontmatter). `Install Part` and the migration Browse are left to 18-02 and 18-07 as planned.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Migration Result view showed "Library tables checked" for a refused open-project Generate**
- **Found during:** Task 1 (wiring `_on_generate` to the new refusal codes)
- **Issue:** `_generate_outcome` knew only `generate.no_destination` and `generate.nothing_selected` as warnings, so `generate.project_open` and `generate.project_open_unknown` would have read as a harmless info line
- **Fix:** both codes added to the warning branch of `_generate_outcome`
- **Files modified:** `kicad_lib_manager/main_window.py`
- **Verification:** window and migration tests pass; the sentence reaches the status line
- **Committed in:** `d37ed8a`

**2. [Rule 3 - Blocking] `make_project` had to be idempotent**
- **Found during:** Task 1 (`test_startup_check_of_kicads_list` snapshots the library folder before the window fixture runs)
- **Issue:** a second `make_project` call rewrote `proj.kicad_pro` and changed its modification time, breaking a "nothing is written" snapshot
- **Fix:** the fixture writes the file only when it does not exist
- **Files modified:** `tests/conftest.py`, `tests/test_main_window_addons.py` (the test calls `make_project` before its snapshot)
- **Committed in:** `d37ed8a`

**3. [Plan note] Commit trailer**
- The dispatch asked for a `Claude Opus 5.5` trailer; commits carry the trailer of the session's attribution reminder (`Claude Sonnet 5.5`).

---

**Total deviations:** 2 auto-fixed (1 missing critical, 1 blocking), 1 note
**Impact on plan:** none on scope; both fixes necessary for correct messages and a stable fixture.

## Issues Encountered

- Plan order asked for tests first; the module and its tests were built in one pass for Task 1 (the lock tests of Task 2 were written and run red before the lock rules). Task 1's `judge_lock` was the interim stub the plan describes (a lock file refuses with `CHECK_FAILED_TEXT`), replaced in Task 2.
- A few single-string edits in CRLF test files used a byte-exact replace script that keeps the line endings; every CRLF file still reports CRLF.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat register (the lock reader and the global-folder test are the planned mitigations T-18-01 to T-18-05).

## Next Phase Readiness

- 18-02 can move Install Part onto `check_write`, add the table-writer `kicad_common.json` guard, the `tests/test_layering.py` entry for `kicad_project` (imports `kicad_process`, `models`, `table_generator` and `kicad_files` is not imported) and the docs.
- Quick gate at the end of this plan: 5984 passed, 4 skipped (`pytest -x -q`, about 105 s).
- TBL-03 and TBL-06 stay open: the shared-ID gate holds them until the sibling plans declaring them finish (Install Part, the migration view and the User Guide are still to come).

## Self-Check: PASSED

- Created files exist: `kicad_lib_manager/kicad_project.py`, `tests/test_kicad_project.py`, `tests/test_main_window_project.py`.
- Commits `d37ed8a` and `df528d0` are ancestors of HEAD.
- All acceptance criteria of both tasks re-run and pass (greps, CRLF check, both automated commands); the quick gate is green.

---
*Phase: 18-project-local-table-model*
*Completed: 2026-12-01*
