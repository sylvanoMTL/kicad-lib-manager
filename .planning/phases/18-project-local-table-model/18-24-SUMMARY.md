---
phase: 18-project-local-table-model
plan: 24
subsystem: ui
tags: [pyside6, kicad-process, project-box, gap-closure, a9a, a9c, in-01, in-02, in-03, tbl-03, tbl-04, tbl-06]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: the shared project check (kicad_project.check_write, 18-01/18-12), the A1 source sentences (18-14), the dialog route (18-13 to 18-23)
provides:
  - "kicad_process._read_process_names (one read) and kicad_running_strict reading once more after a failed read"
  - "MainWindow._busy_cursor around the three check_write calls"
  - "_log_root with the A1 source sentence (one mapping, _SOURCE_SENTENCES)"
  - "_switch_root resets _ticks_for and _ticks_pending"
  - "box_labels with the shortest distinguishing end of the folder"
affects: [18-25]

actuals:
  tokens: 21000
  tasks: 3
  commits: 6
commits: 6
plan_head_before: 965c4e5850e57d7f06c4d15bb3f2ca057023ab8f
plan_head_after: e238487dae4e6b360a1536e47afddc7dc9bac42e

tech-stack:
  added: []
  patterns:
    - "A retry lives inside the one strict check, so every strict caller shares it and none can forget it"
    - "A wait cursor is a context manager with the restore in a finally"

key-files:
  created: []
  modified:
    - kicad_lib_manager/kicad_process.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/collection.py
    - kicad_lib_manager/kicad_project.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_kicad_process.py
    - tests/test_main_window_project.py
    - tests/test_main_window_import.py
    - tests/test_main_window_root.py
    - tests/test_kicad_project.py
    - tests/test_help_dialog.py

key-decisions:
  - "The cursor wraps only the synchronous check_write calls, because the process list is read inside them and nowhere else on a press (A9 discretion)"
  - "The Source values stay as internal names; nothing shows them any more"
  - "A label's end is the shortest trailing folder part no other item of that name shares at that length, the whole folder as last resort"

requirements-completed: [TBL-03, TBL-04, TBL-06]

coverage:
  - id: D1
    description: "A first process read that times out, cannot start, exits non-zero or lists no process is read once more (each read timeout=5); two failures give None; a good first read is never repeated; the lenient check and every strict caller share it"
    requirement: TBL-03
    verification:
      - kind: unit
        ref: "tests/test_kicad_process.py#test_strict_check_reads_once_more_after_a_failed_read"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_process.py#test_strict_check_gives_none_after_two_failed_reads"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_process.py#test_strict_check_reads_once_after_a_good_listing"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_process.py#test_lenient_check_shares_the_retry"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_process.py#test_every_strict_caller_uses_the_retrying_check"
        status: pass
    human_judgment: false
  - id: D2
    description: "Generate Tables and Install Part's table step run the project check under a wait cursor that is given back after a write, a refusal and an exception"
    requirement: TBL-03
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_generate_shows_a_busy_cursor_while_the_project_check_runs"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_import.py#test_install_check_shows_a_busy_cursor"
        status: pass
    human_judgment: false
  - id: D3
    description: "The start log line says where the folder came from with the A1 sentence (or the folder alone for your own choice), never an old tag"
    requirement: TBL-06
    verification:
      - kind: integration
        ref: "tests/test_main_window_root.py#test_start_log_names_the_source_with_its_sentence"
        status: pass
    human_judgment: false
  - id: D4
    description: "A folder switch forgets which project the ticks came from, so picking the same project again reads its lists"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_root.py#test_ticks_are_read_again_for_the_same_project_after_a_switch"
        status: pass
    human_judgment: false
  - id: D5
    description: "Two projects of one name in folders of one name read apart in the box, by the shortest distinguishing end of the folder"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_kicad_project.py#test_box_labels_tell_same_named_parents_apart"
        status: pass
    human_judgment: false
  - id: D6
    description: "The User Guide's refused-switch sentence has its space and the project pages say how same-named projects read; CLAUDE.md states the retry, the busy cursor and the label rule"
    requirement: TBL-06
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_refused_switch_sentence_reads_correctly"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_project_page_says_how_same_named_projects_read"
        status: pass
      - kind: unit
        ref: "tests/test_docs_split.py"
        status: pass
    human_judgment: false
  - id: D7
    description: "That Generate Tables right after KiCad starts no longer says the app could not check, and that the wait cursor reads well while it waits"
    verification: []
    human_judgment: true
    rationale: "The tests stub the process list; only the owner's real tasklist right after a KiCad start shows whether one retry is enough and how the wait feels"

duration: 35min
completed: 2026-12-02
---

# Phase 18 Plan 24: The process list is read twice, the start log and the box labels (A9a, A9c, IN-01, IN-02, IN-03) Summary

**The KiCad-open check reads the process list once more before it counts as not made (under a wait cursor), the start log uses the box's own source sentence, a folder switch resets the tick source, and same-named projects in same-named folders read apart in the box.**

## The read and retry rule as coded

`kicad_process._read_process_names(platform)` is one read: the same command as before (tasklist CSV on win32, `ps -A -o comm=` elsewhere), `timeout=5`, giving None when the command cannot start (OSError), raises a SubprocessError (a timeout included), ends with a non-zero exit code or lists no process; otherwise the raw names. `kicad_running_strict` calls it once; on None it calls it once more; None after the second read gives None (D-43 fail-closed unchanged); a first read that succeeds is never repeated. `kicad_running` is `kicad_running_strict(...) or []` and so shares the retry. `kicad_project.process_check`, the six `catalog/pcm_ops.py` defaults and `CatalogServices.kicad_running_strict` still bind `kicad_running_strict`, which `test_every_strict_caller_uses_the_retrying_check` pins (the module value of `process_check` is replaced by conftest in every test, so that one is read from the source).

## The three places the busy cursor wraps

`MainWindow._busy_cursor()` (a `@contextmanager`: `QApplication.setOverrideCursor(QCursor(WaitCursor))`, `yield`, `restoreOverrideCursor()` in a finally) wraps:

1. `_on_generate`: the `kicad_project.check_write(...)` before the ticks and the write (Generate Tables stays synchronous and returns its Issues).
2. `_install_tables`: the `check_write` for a new library.
3. `_install_tables`: the `check_write` before a repoint.

## The four start-log lines

`_log_root` takes the sentence from `_SOURCE_SENTENCES[self._source]`, the mapping the Library collection box uses:

- `Library folder: {path}. Opened with --library-root for this run only; your saved folder is not changed.`
- `Library folder: {path}. Opened with KICAD_LIBMGR_ROOT for this run only; your saved folder is not changed.`
- `Library folder: {path}. This is the folder KiCad reads (KICAD_LIB_GITHUB).`
- `Library folder: {path}` (your own choice)

No log line shows an old tag; `Source`'s values are internal names now (docstring in collection.py).

## The label rule with examples

An item whose name (letter case ignored) is shared reads `{Name} ({end})`: `end` is the shortest trailing part of its parent folder, counted in folder names, that no other item of that name shares at the same length (folder names compared with casefold), joined with the system separator; when none is unique, the whole parent folder.

- `work/proj/board` and `old/proj/board`: `board (work\proj)` and `board (old\proj)`
- `a/x/proj`, `b/y/proj`, `c/other`: `board (x\proj)`, `board (y\proj)`, `board (other)`
- `proj/board` and `x/proj/board`: `board (proj)` and `board (x\proj)`
- a drive root: `board (C:\)` (the whole folder)

The item's data is still the `.kicad_pro` path and its tooltip the full folder.

## IN-02

`_switch_root` sets `_ticks_for = None` and `_ticks_pending = False` next to `_scan_result = None`, so the scan after a switch, and a later pick of the same project, read its lists again.

## Docs changed

- CLAUDE.md, Project library lists bullet: the label rule, the second read and the busy cursor; Library Catalog: the second read in the KiCad-must-be-closed sentence.
- User Guide: the missing space in the refused-switch sentence (IN-01), and both places that said "folder's name in brackets" (the generating list step and Picking a project) now say the end of the folder, with "or more of the folder when that name is shared too".

## Task Commits

1. **Task 1 (tracer): A9a** - `eae2d19` (test, RED), `a7cab7a` (feat, GREEN)
2. **Task 2: A9c, IN-02** - `091b213` (test, RED), `70c46b8` (feat, GREEN)
3. **Task 3: IN-03, IN-01, docs** - `fe51ef2` (test, RED), `e238487` (feat, GREEN)

**Plan metadata:** the docs commit that carries this SUMMARY, STATE.md and ROADMAP.md.

Tracer gate: the tracer's verify (five modules, 334 passed, 1 skipped) passed before Task 2; expansion continued.

## RED evidence

- Task 1: 11 failed on the new tests: the five process tests (a second read never happened, `len(calls) == 1`), the three busy-cursor parameter cases and the install case (`[None] == [WaitCursor]`). Each ran up to its planned assertion, so each fails for the missing feature.
- Task 2: 6 failed: the five start-log tests (old `(set by ...)` tag) and the switch test, which stopped at `_ticks_for is None` (the old value was still the project file).
- Task 3: 3 failed: the label test (old single-name form), the refused-switch sentence (`runs,while`) and the project page ("or more of the folder" absent).
- The classifier `gsd_run check tdd-red-evidence` was not run (earlier plans of this phase recorded RED as pytest text).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Test fault] The IN-02 test confirmed the box too late**
- **Found during:** Task 2 (GREEN)
- **Issue:** the RED test set the box text but never confirmed it (the box resolves on editing finished or activation, not on every keystroke), so the read-back never started.
- **Fix:** the test calls `window._on_dest_changed()` after setting the text; this edit is in the GREEN commit `70c46b8`. The RED commit's failing assertion (`_ticks_for is None`) was the behavioural change, so the RED is genuine.
- **Files modified:** tests/test_main_window_root.py

**2. [Plan expectation] The User Guide's generating step was also updated**
- The plan named one sentence (Picking a project). The generating list step said "show their folder's name in brackets", which the new rule makes incomplete, so it now says "show the end of their folder in brackets". No test pinned the old text.

---

**Total deviations:** 1 auto-fixed (Rule 1), 1 noted
**Impact on plan:** none; no scope change.

## Issues Encountered

The first quick gate run stopped on `tests/test_install_verify.py::test_elsewhere_real_stock`, a `< 5 s` timing assertion over the real KiCad stock libraries that ran while the machine was busy (it passed alone, 0.6 s, and in the full rerun). It is unrelated to this plan's files; logged here and not changed.

## Verification

- Task 1 verify (five modules): 334 passed, 1 skipped. Task 2 verify: 367 passed. Task 3 verify: 283 passed, 1 skipped, and the scan clean. `prepublish_scan` was clean before every commit.
- Quick gate: `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` gave **6223 passed, 4 skipped** (112 s on the rerun; the four skips are the symlink-privilege and real-config skips already in the budget).
- Acceptance greps: `_read_process_names` def 1, `timeout=5` 2, `_busy_cursor` def 1, `with self._busy_cursor():` 3, `setOverrideCursor|restoreOverrideCursor` 2, `self._source.value` 0, `_SOURCE_SENTENCES[self._source]` 2, `self._ticks_for = None` 1, `notify.show_outcome(` in main_window.py 1, the sentence strings in help_dialog.py and CLAUDE.md 1 each.
- Line endings: kicad_process.py, main_window.py, collection.py, help_dialog.py, CLAUDE.md, tests/test_kicad_process.py, tests/test_main_window_import.py, tests/test_main_window_root.py and tests/test_help_dialog.py keep CR count equal to line count; kicad_project.py, tests/test_main_window_project.py and tests/test_kicad_project.py stay LF.
- No test starts the real tasklist: the new tests replace `kicad_process.run_process` or `kicad_project.process_check`.

## Known Stubs

None.

## Threat Flags

None. T-18-62 (the retry only reads again; two failures stay None, which every strict caller refuses) and T-18-64 (distinct labels; the write still uses the item's data) are mitigated as the plan says; T-18-63 (up to two reads of 5 s on the GUI thread) is accepted and shown by the busy cursor.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

Ready for 18-25. The owner can check D7: press Generate Tables right after starting KiCad and see that the check no longer reports that it could not be made, with the wait cursor while it reads.

## Self-Check: PASSED

- Commits eae2d19, a7cab7a, 091b213, 70c46b8, fe51ef2 and e238487 exist on main.
- Modified files exist; no new source file was created.
- The quick gate is green.
