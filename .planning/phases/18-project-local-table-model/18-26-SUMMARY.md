---
phase: 18-project-local-table-model
plan: 26
subsystem: kicad-process
tags: [kicad-process, toolhelp, ctypes, gap-closure, a13, g1, tbl-03]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: the strict KiCad-open check with its tasklist retry (18-24, A9a)
provides:
  - "kicad_process._snapshot_process_names: the Toolhelp snapshot read through ctypes (image names only)"
  - "kicad_process._PROCESSENTRY32W, _TH32CS_SNAPPROCESS, _INVALID_HANDLE_VALUE"
  - "kicad_running_strict asks the snapshot first on win32; tasklist with its retry is the fallback"
affects: [18-29]

actuals:
  tokens: 11500
  tasks: 2
  commits: 4
commits: 4
plan_head_before: fd347472a14415d26162b104db67241d81b99c16
plan_head_after: 6f96972199e665c5f23e61ec7d80fe3579d311a0

tech-stack:
  added: []
  patterns:
    - "One strict entry point, two readers: the snapshot first, the process-list read only when the snapshot gives None; None keeps one meaning (unknown) for both"

key-files:
  created: []
  modified:
    - kicad_lib_manager/kicad_process.py
    - tests/test_kicad_process.py
    - tests/test_pcm_ops.py
    - tests/test_docs_split.py
    - CLAUDE.md

key-decisions:
  - "On Windows the KiCad-open check reads the program names with the Toolhelp snapshot first; tasklist with its 18-24 retry runs only when the snapshot gives None (A13 supersedes A9a as the primary reader)"
  - "A snapshot that fails, lists nothing or hits a ctypes / OS error is None (unknown), never 'KiCad closed'; the snapshot is asked once per check and never retried"

requirements-completed: [TBL-03]

coverage:
  - id: D1
    description: "On Windows the KiCad-open check reads the program names with the Toolhelp snapshot (no child process); tasklist with its retry is only the fallback; a failed or empty listing is unknown"
    requirement: TBL-03
    verification:
      - kind: unit
        ref: "tests/test_kicad_process.py#test_snapshot_names_are_read_first_and_no_process_is_started"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_process.py#test_failed_snapshot_falls_back_to_tasklist_with_its_retry"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_process.py#test_strict_check_gives_none_when_snapshot_and_tasklist_fail"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_process.py#test_snapshot_reader_lists_this_interpreter"
        status: pass
    human_judgment: false
  - id: D2
    description: "Other systems never take a snapshot and import touches no Windows API"
    requirement: TBL-03
    verification:
      - kind: unit
        ref: "tests/test_kicad_process.py#test_other_systems_never_take_a_snapshot"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_process.py#test_snapshot_reader_gives_none_off_windows"
        status: pass
    human_judgment: false
  - id: D3
    description: "CLAUDE.md says the program names are read directly, the process list only as the fallback"
    verification:
      - kind: unit
        ref: "tests/test_docs_split.py#test_claude_md_says_the_program_names_are_read_directly"
        status: pass
    human_judgment: false
  - id: D4
    description: "Generate Tables pressed right after KiCad starts says 'Close this project in KiCad first' instead of the could-not-check sentence"
    requirement: TBL-03
    verification: []
    human_judgment: true
    rationale: "The stall of tasklist happens only while the real KiCad starts; the owner confirms it in 18-29 (Generate Tables while KiCad loads)"

duration: 20min
completed: 2026-12-02
---

# Phase 18 Plan 26: Toolhelp snapshot for the KiCad-open check Summary

**On Windows the KiCad-open check reads the process image names with the Toolhelp snapshot through ctypes (about 20 ms, no child process); tasklist with its retry stays only as the fallback, and a failed or empty listing stays unknown.**

## Performance

- **Duration:** about 20 min
- **Completed:** 2026-12-02
- **Tasks:** 2 (a tracer and a docs task, both TDD)
- **Files modified:** 5

## Accomplishments

- **The reader as coded** (`kicad_lib_manager/kicad_process.py`): `_snapshot_process_names()` returns None at once when `sys.platform != "win32"`. On Windows it uses a private `ctypes.WinDLL("kernel32", use_last_error=True)` with explicit prototypes: `CreateToolhelp32Snapshot(c_uint32, c_uint32) -> c_void_p`, `Process32FirstW` and `Process32NextW(c_void_p, POINTER(_PROCESSENTRY32W)) -> c_int`, `CloseHandle(c_void_p) -> c_int`. The handle is pointer-sized (`c_void_p`), so a 64-bit handle is never truncated; `_PROCESSENTRY32W` has `th32DefaultHeapID` as `c_size_t` (ULONG_PTR) and `szExeFile` as `c_wchar * 260`; `dwSize` is set from `ctypes.sizeof` (568 bytes on this 64-bit Python, 556 on 32-bit), and `CloseHandle` runs in a `finally`. Failure cases that give None: a NULL or `INVALID_HANDLE_VALUE` handle, a false `Process32FirstW`, `OSError`, `AttributeError`, `ValueError` or `ctypes.ArgumentError`, and a list with no (or only blank) names.
- **Order of readers in `kicad_running_strict`:** snapshot first on win32 (asked once, never retried); when it gives None, the 18-24 fallback runs unchanged (`_read_process_names`, once more on None, None after the second failure, each read `timeout=5`); every other platform goes straight to the `ps` read with its retry. The KiCad-name filter, the sorted result, `kicad_running` and every strict caller binding are untouched, so all callers get the snapshot.
- **Smoke test on this machine:** the real snapshot read 680 names and held the interpreter's own image name (`python.exe`); `PROCESSENTRY32W` measured 568 bytes; `kicad_running_strict()` returned `[]` (KiCad closed). Read only: no test spawns the real `tasklist`.
- **Docs:** CLAUDE.md names the direct read first in the Project library lists bullet and in the Library Catalog KiCad-must-be-closed sentence, and keeps "once more when the first read fails" for the fallback. The User Guide holds no sentence about how the process list is read (`grep -c "process list"` on `help_dialog.py` prints 0), so it is unchanged.

## TDD Gate Compliance

- RED `433f2ea` (`test(18-26)`): five of the new tests failed on their planned assertion (snapshot not asked, `_snapshot_process_names` / `_PROCESSENTRY32W` absent, `None()` call for the off-Windows test); the 28 existing tests stayed green. To keep the RED commit importable the fixture used `raising=False` and `getattr(..., None)` there; the GREEN commit tightened both. `test_other_systems_never_take_a_snapshot` passes in RED by design (it pins existing behaviour).
- GREEN `692863c` (`feat(18-26)`): all new tests pass.
- RED `76a47f7` and GREEN `6f96972` for the CLAUDE.md docs test (RED failed on `0 >= 2`).
- No refactor commit.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] tests/test_pcm_ops.py reached the real snapshot**
- **Found during:** Task 1 verify
- **Issue:** `test_unknown_kicad_state_refuses_every_write` stubbed only `subprocess.run` to fail and expected `kicad_running_strict()` to be None; with the snapshot asked first it read the real process list and returned `[]`.
- **Fix:** the test also replaces `kicad_process._snapshot_process_names` with a function that gives None (both readers fail, as the test means).
- **Files modified:** tests/test_pcm_ops.py (not in the plan's `files_modified`)
- **Commit:** 692863c

**2. [Process] Appended tests first written with LF**
- The new tests of `tests/test_kicad_process.py` were appended with a heredoc (LF) and the file was then normalised: only the bare-LF lines I had just added were turned into CRLF (existing bytes unchanged; CR count equals line count, 304). Every later edit to a CRLF file used the Edit tool.

**Total deviations:** 1 auto-fixed (Rule 1), 1 process note. **Impact:** none on behaviour.

## Known Stubs

None.

## Threat Flags

None. The snapshot lists image names of all processes in memory only; no per-process handle is opened and nothing is logged or written (T-18-69, accepted).

## Verification

- Task 1 command (kicad_process, kicad_project, pcm_ops, layering, main_window_project, main_window_import): 361 passed, 1 skipped after the pcm_ops fix.
- Task 2 command (test_docs_split, test_help_dialog) 130 passed; prepublish_scan clean on the changed files.
- Quick gate: `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` gave 6230 passed, 4 skipped.
- Acceptance greps: `def _snapshot_process_names` 1, Toolhelp API names 12, `class _PROCESSENTRY32W` 1, `ctypes.c_size_t` 1, `timeout=5` 2, `def _read_process_names` 1, process_check binding 1, fixture and constant 2, six tests 6, "the program names are read directly" 2, "once more when the first read fails" 1, `process list` in help_dialog 0. CR count equals line count in all four CRLF files.

## Next

Ready for 18-27. The owner confirms A13 in 18-29 (Generate Tables while KiCad loads).

## Self-Check: PASSED

Files exist (kicad_process.py, test_kicad_process.py, test_pcm_ops.py, test_docs_split.py, CLAUDE.md); commits 433f2ea, 692863c, 76a47f7, 6f96972 are on main.
