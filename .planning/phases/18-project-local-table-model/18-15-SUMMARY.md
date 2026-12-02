---
phase: 18-project-local-table-model
plan: 15
subsystem: main-window-dialogs
tags: [dialogs, library-folder, restore-backup, rescan, notify, gap-closure, a4, tbl-06]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: MainWindow._notify, _dialog_parent, notify.show_outcome and the dialogs recorder (18-13, 18-14)
provides:
  - Dialogs for a refused or failed library-folder switch, Show Library Folder in Explorer, Restore Backup, an ignored drop, an action refused while busy and a failed user-started scan
  - _scan_title, the mark of a scan the user started (the automatic scans never carry it)
  - The Dialogs bullet of CLAUDE.md and the User Guide's library folder page name these dialogs
affects: [18-16 (Pin, path-variable and catalog follow-up dialogs use the same _notify)]

actuals:
  tokens: 10200
  tasks: 3
  commits: 5
plan_head_before: 2cda1597ba2ec10de641306d41d5761a62ae4449
plan_head_after: cef4f54d05179855c9113e90c49646cf8ccbe825
commits: 5

tech-stack:
  added: []
  patterns:
    - "A scan the user starts sets _scan_title just before _start_scan; _on_scan_error shows its dialog only when it is set and _finish_scan clears it first, so a follow-up scan never inherits it"
    - "Busy refusals log their sentence and show it again as an information dialog; programmatic callers (_start_scan) keep the log line only"

key-files:
  created: []
  modified:
    - kicad_lib_manager/main_window.py
    - CLAUDE.md
    - kicad_lib_manager/widgets/help_dialog.py
    - tests/test_main_window_root.py
    - tests/test_main_window_project.py
    - tests/test_main_window_import.py
    - tests/test_main_window.py
    - tests/test_help_dialog.py

key-decisions:
  - "Same-folder switch (status-bar message only) and a drag refused while a scan runs stay without a dialog: nothing was refused for the user, or no drop happens"
  - "_on_rescan checks the worker itself and logs only the busy line (no Rescanning repository... line before a refusal); _start_scan keeps its own guard for programmatic callers"
  - "The Import Part busy case of _import_busy (import window already open or scan running) stays silent as before; only the migration-window and catalog refusals show a dialog, as the plan lists"

patterns-established:
  - "Title constants of the main window's dialogs (_FOLDER_TITLE, _IMPORT_TITLE, _RESCAN_TITLE, _ATOMIC_TITLE, _MIGRATE_TITLE, _KICAD_PATH_TITLE) next to the shared busy sentences (_SCAN_RUNNING_TEXT, _NO_SCAN_RESULT_TEXT)"

requirements-completed: [TBL-06]

coverage:
  - id: D1
    description: "A refused library-folder switch (busy), an unusable folder, a failed folder check and the two Show Library Folder in Explorer failures show one Library Folder dialog; the log line and the status-bar message stay"
    requirement: "TBL-06"
    verification:
      - kind: unit
        ref: "tests/test_main_window_root.py#test_busy_switch_shows_a_library_folder_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_root.py#test_unusable_folder_shows_an_error_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_root.py#test_explorer_failures_show_dialogs"
        status: pass
    human_judgment: false
  - id: D2
    description: "A failed Restore Backup shows one error dialog with its error lines; an ignored drop shows one Import Part warning dialog; a drag refused while a scan runs stays in the status bar"
    requirement: "TBL-06"
    verification:
      - kind: unit
        ref: "tests/test_main_window_project.py#test_failed_restore_shows_a_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_import.py#test_ignored_drop_shows_a_dialog"
        status: pass
    human_judgment: false
  - id: D3
    description: "An action refused because a scan runs or a window is open shows one information dialog with the existing sentence; a scan the user started that fails shows one error dialog titled after the action; the start scan, a migration follow-up scan and a programmatic refusal show none"
    requirement: "TBL-06"
    verification:
      - kind: unit
        ref: "tests/test_main_window.py#test_busy_refusals_show_information_dialogs"
        status: pass
      - kind: unit
        ref: "tests/test_main_window.py#test_other_refusals_show_information_dialogs"
        status: pass
      - kind: unit
        ref: "tests/test_main_window.py#test_failed_user_scan_shows_a_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_main_window.py#test_programmatic_scan_refusal_shows_no_dialog"
        status: pass
    human_judgment: false
  - id: D4
    description: "CLAUDE.md and the User Guide name the dialogs of the main window's folder and scan actions"
    requirement: "TBL-06"
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_help_library_folder_page"
        status: pass
    human_judgment: false

duration: 20min
completed: 2026-12-02
---

# Phase 18 Plan 15: Folder and scan action dialogs Summary

**The main window's folder switch, Show Library Folder in Explorer, Restore Backup, ignored drops, busy refusals and user-started scans now say why in one dialog each through `MainWindow._notify`, while every log line stays and the automatic scans stay log-only.**

## Performance

- **Duration:** about 20 min
- **Completed:** 2026-12-02
- **Tasks:** 3 (1 tracer, 2 auto; tasks 1 and 2 with a RED and a GREEN commit)
- **Files modified:** 8

## Accomplishments

- A library-folder switch that is refused or fails, and Show Library Folder in Explorer when it cannot open, show a `Library Folder` dialog (the tracer).
- Restore Backup, an ignored drop, an action refused while busy and a Rescan the user started that fails show their dialogs; the start scan, the scans after a switch, an install, a migration or a catalog job stay in the log.
- CLAUDE.md's Dialogs bullet lists the titles and the rules; the User Guide's library folder page says a refused switch shows a message box.

## Call sites as coded

| Action | Title | Level | Sentence |
| ------ | ----- | ----- | -------- |
| `_refuse_switch` (every busy refusal of a switch: `_request_switch`, `_switch_root`, `_open_choose_folder`, `_open_new_collection`) | `Library Folder` | warning | the busy sentence |
| `_on_root_checked`, folder not usable | `Library Folder` | error | `Not using {path}: {reason}` |
| `_on_root_check_failed` | `Library Folder` | error | `Library folder step failed: {text}` |
| `_open_library_folder`, folder deleted | `Library Folder` | error | `Cannot open {root}: the folder no longer exists. Choose another library folder.` |
| `_open_library_folder`, desktop refuses | `Library Folder` | warning | `Could not open {root} in Explorer. ...` |
| `_on_restore_backup`, any ERROR issue | `Restore Backup` | error | the error texts (one box, several lines) |
| `dropEvent`, three ignored branches (`_drop_ignored`) | `Import Part` | warning | the `Drop ignored: ...` sentence |
| `_open_import`, migration window open / catalog works | `Import Part` | info | `Close the migration window before importing.` / `Wait for the library catalog to finish.` |
| `_on_rescan`, scan running | `Rescan` | info | `A scan is already running; request ignored.` |
| `_on_library_rescan_requested`, scan running / no result | `Rescan` | info | that sentence / `No scan result yet; rescan first.` |
| `_open_atomic_check`, scan running / no result | `Check Atomic Parts` | info | the same two sentences |
| `_open_migration`, scan running / import open / catalog works / nothing to migrate | `Migrate to Atomic Libraries` | info | the four existing sentences |
| `_on_set_kicad_path`, scan running | `Set KiCad Footprint Path` | info | `A scan is already running; request ignored.` |
| `_on_scan_error` with `_scan_title` set (Rescan, Rescan this library, Set KiCad Footprint Path) | the action's title | error | `Scan error: {msg}` |

## Left log-only or status-bar-only, and why

- The automatic start scan, the scan after a folder switch and the post-install, migration and catalog follow-up scans: background messages (A4), asserted by `test_failed_user_scan_shows_a_dialog`.
- `_start_scan` refusing a second scan: its callers are programmatic; the user entry points check the worker first (`test_programmatic_scan_refusal_shows_no_dialog`).
- A drag refused while a scan runs (`_refuse_busy_drag`): no drop happens, so it stays a status-bar message.
- A switch to the folder already in use: the status-bar message `_SAME_FOLDER_TEXT` only; nothing was refused (`test_same_folder_shows_no_dialog`).
- `_open_import` when the import window is already open or a scan runs (`_import_busy`): silent as before; the plan lists only the migration-window and catalog refusals for Import Part.

## Task commits

| Task | Phase | Commit | Message |
| ---- | ----- | ------ | ------- |
| 1 | RED | 33547f6 | test(18-15): a refused or failed library-folder switch and Explorer request show a Library Folder dialog (failing) |
| 1 | GREEN | 86e02c5 | feat(18-15): a refused or failed library-folder switch and Explorer request say why in a Library Folder dialog |
| 2 | RED | f6e9338 | test(18-15): Restore Backup, ignored drops, busy refusals and a failed user scan expect their dialogs (failing) |
| 2 | GREEN | 1011b2a | feat(18-15): Restore Backup, ignored drops, busy refusals and a failed user scan say why in a dialog |
| 3 | docs | cef4f54 | docs(18-15): CLAUDE.md and the User Guide name the dialogs of the main window's folder and scan actions |

## TDD Gate Compliance

- RED (task 1): `test_busy_switch_shows_a_library_folder_dialog`, `test_unusable_folder_shows_an_error_dialog` and `test_explorer_failures_show_dialogs` failed on the planned assertion (`[]` recorded, one call expected). `test_same_folder_shows_no_dialog` passed at RED (guard against a dialog for the same-folder status message). Semantic check: the target tests ran and failed for the intended reason.
- RED (task 2): `test_failed_restore_shows_a_dialog`, `test_ignored_drop_shows_a_dialog`, `test_busy_refusals_show_information_dialogs`, `test_other_refusals_show_information_dialogs` and `test_failed_user_scan_shows_a_dialog` failed on no dialog recorded (or the missing `_scan_title`); `test_programmatic_scan_refusal_shows_no_dialog` passed at RED as a guard.
- GREEN: all pass after `86e02c5` and `1011b2a`. No REFACTOR commit.

## Deviations from Plan

None - plan executed exactly as written. One test-authoring slip fixed before the RED commit: a `QMimeData` built inline for a `QDropEvent` is not owned by the event and crashed the test run (access violation); the mime data are kept in variables, as the existing drop tests do.

## Verification

- Task 1: `tests/test_main_window_root.py` plus the chooser tests: 119 passed.
- Task 2: `tests/test_main_window_project.py tests/test_main_window_import.py tests/test_main_window.py` (-n 0): 240 passed; root, migration, chooser, checkout warning, catalog, catalog jobs and add-ons modules: 245 passed.
- Task 3: `tests/test_help_dialog.py tests/test_docs_split.py` (-n 0): 121 passed.
- Quick gate (`pytest -x -q`): 6123 passed, 4 skipped (three symlink privilege on Windows, one real-config test), 43 corpus deselected.
- `scripts/prepublish_scan.py` clean on every committed file set; CRLF kept in the CRLF files (checked byte by byte: no bare LF).

## Known Stubs

None.

## Threat Flags

None. T-18-46 mitigated: `_scan_title` is set only by the user's Rescan, Rescan this library and Set KiCad Footprint Path, and cleared first thing in `_finish_scan`; the test asserts no box for the start scan and for the migration follow-up scan.

## Self-Check: PASSED

All five commits are ancestors of HEAD, the modified files exist, the acceptance greps hold (`_FOLDER_TITLE` 1, `"Restore Backup", [` 1, `_scan_title` 7 non-comment lines, `notify.show_outcome(` 1) and the quick gate is green.
