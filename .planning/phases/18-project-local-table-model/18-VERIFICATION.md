---
phase: 18-project-local-table-model
verified: 2026-12-02T22:30:00Z
status: gaps_found
score: 23/26 must-haves verified
covered_files:
  - .planning/phases/18-project-local-table-model/18-01-PLAN.md
  - .planning/phases/18-project-local-table-model/18-01-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-02-PLAN.md
  - .planning/phases/18-project-local-table-model/18-02-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-03-PLAN.md
  - .planning/phases/18-project-local-table-model/18-03-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-04-PLAN.md
  - .planning/phases/18-project-local-table-model/18-04-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-05-PLAN.md
  - .planning/phases/18-project-local-table-model/18-05-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-06-PLAN.md
  - .planning/phases/18-project-local-table-model/18-06-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-07-PLAN.md
  - .planning/phases/18-project-local-table-model/18-07-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-08-PLAN.md
  - .planning/phases/18-project-local-table-model/18-08-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-09-PLAN.md
  - .planning/phases/18-project-local-table-model/18-09-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-10-PLAN.md
  - .planning/phases/18-project-local-table-model/18-10-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-11-PLAN.md
  - .planning/phases/18-project-local-table-model/18-11-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-12-PLAN.md
  - .planning/phases/18-project-local-table-model/18-12-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-13-PLAN.md
  - .planning/phases/18-project-local-table-model/18-13-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-14-PLAN.md
  - .planning/phases/18-project-local-table-model/18-14-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-15-PLAN.md
  - .planning/phases/18-project-local-table-model/18-15-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-16-PLAN.md
  - .planning/phases/18-project-local-table-model/18-16-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-17-PLAN.md
  - .planning/phases/18-project-local-table-model/18-17-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-18-PLAN.md
  - .planning/phases/18-project-local-table-model/18-18-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-19-PLAN.md
  - .planning/phases/18-project-local-table-model/18-19-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-20-PLAN.md
  - .planning/phases/18-project-local-table-model/18-20-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-21-PLAN.md
  - .planning/phases/18-project-local-table-model/18-21-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-22-PLAN.md
  - .planning/phases/18-project-local-table-model/18-22-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-23-PLAN.md
  - .planning/phases/18-project-local-table-model/18-23-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-24-PLAN.md
  - .planning/phases/18-project-local-table-model/18-24-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-25-PLAN.md
  - .planning/phases/18-project-local-table-model/18-25-SUMMARY.md
  - kicad_lib_manager/collection.py
  - kicad_lib_manager/kicad_process.py
  - kicad_lib_manager/kicad_project.py
  - kicad_lib_manager/main_window.py
  - kicad_lib_manager/widgets/catalog_dialog.py
  - kicad_lib_manager/widgets/help_dialog.py
  - kicad_lib_manager/widgets/library_table.py
  - kicad_lib_manager/widgets/notify.py
covered_digest: "v4:sha256:974d5f937125092634f9984e93cacb6928f8b558e2ab947b59d0c100baa03cea"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: gaps_found
  previous_score: 12/25
  gaps_closed:
    - "A8: the ticks are locked while the box holds no project, Select All / Deselect All disabled, A10 tooltip (18-21; main_window.py 1796-1822, library_table.py 189-238)"
    - "A9b: a licence page that opens with a refusal also shows one dialog titled after the job (18-23; catalog_dialog.py 2388-2407, 2448-2465)"
    - "A9c: the start log line names the folder source with the A1 sentence (18-24; main_window.py 701-704, one mapping _SOURCE_SENTENCES)"
    - "WR-01 (re-review): a dropped file's box and the import window come after the drop (18-22; main_window.py 2564-2595)"
    - "WR-02 (re-review): the path-variable question and dialog open over the window the step started from (18-22; _sync_path_vars(origin=...), main_window.py 3043-3060, 3450, 3553, 4021)"
    - "WR-03 (re-review): a path-variable step that never asked stays in the log (18-22; main_window.py 3105-3112)"
    - "WR-04 (re-review): a failed Discard Download / Keep Current Version shows one dialog (18-23; catalog_dialog.py 2790-2800, 3026-3033; _release_download stays log-only)"
    - "IN-01 (re-review): 'while a scan runs, while the import window' has its space (help_dialog.py 160-161)"
    - "IN-02 (re-review): _ticks_for and _ticks_pending are reset in _switch_root (main_window.py 1287-1288)"
    - "IN-03 (re-review): same-named projects in same-named folders read apart (kicad_project.box_labels 454-487, shortest unique trailing part, whole folder as last resort)"
    - "IN-04 (re-review): notify.show_outcome deletes its box after exec() (notify.py, deleteLater in finally)"
  gaps_remaining:
    - "A9a, still open in practice after the owner look (18-25 step 5), superseded by A13 (Toolhelp snapshot)"
    - "A11 (action bar), not built; supersedes the A7 placement 18-20 built"
    - "A12 (greyed locked ticks), not built"
  regressions: []
gaps:
  - truth: "A13 / G1 (supersedes A9a): the KiCad-open check reads the program names with the Windows Toolhelp snapshot (CreateToolhelp32Snapshot, Process32FirstW, Process32NextW through ctypes: names only, no subprocess, no per-process query); tasklist with its retry stays only as the fallback when the snapshot cannot be taken; an empty or failed listing stays unknown (None), never 'KiCad closed'; Generate Tables pressed right after KiCad starts says 'Close this project in KiCad first', not 'could not check'"
    status: failed
    reason: "Not built. kicad_process.py _read_process_names (22-46) still runs tasklist.exe (win32) or ps once with timeout=5; kicad_running_strict (49-66) reads it twice at most. There is no ctypes, no Toolhelp call anywhere in kicad_lib_manager/ or tests/ (grep for Toolhelp / CreateToolhelp32Snapshot / Process32 matches only .planning files). The 18-24 retry (A9a) is therefore not closed in practice: the owner look 18-25 step 5 showed 'The app could not check whether KiCad has this project open' while KiCad started, because tasklist stalls for more than 5 s and both reads can fall inside the stall (a probe saw one read time out and the next take 2.2 s). Marked failed by the owner look; the retry stays as the fallback."
    artifacts:
      - path: "kicad_lib_manager/kicad_process.py"
        issue: "only a subprocess read (tasklist / ps), 5 s limit per read, no Toolhelp snapshot"
      - path: "tests/test_kicad_process.py"
        issue: "the tests stub run_process only; none stubs a snapshot reader"
    missing:
      - "On win32 a snapshot reader through ctypes (CreateToolhelp32Snapshot with TH32CS_SNAPPROCESS, Process32FirstW, Process32NextW, CloseHandle; PROCESSENTRY32W szExeFile), returning the image names"
      - "kicad_running_strict tries the snapshot first; only when it cannot be taken (INVALID_HANDLE_VALUE, an error, an empty listing, a non-Windows platform) does it fall back to the tasklist / ps read with its retry; None on a failed fallback keeps its meaning (D-43)"
      - "Tests that stub the snapshot reader (names with KiCad, without KiCad, failing, empty) and prove the fallback is used only after a failed snapshot; none starts a real tasklist; the busy cursor of 18-24 stays"
      - "CLAUDE.md and the User Guide say the names are read directly"
  - truth: "A11 / G2 (replaces the A7 placement of both buttons): one slim row, no group box and no title, between the KiCad project box and the trees, always visible (also above the empty-collection page): on the left a green filled button '+ Import Part into Custom...' (white text contrast at least 4.5:1, normal disabled look), on the right 'Rescan'; the Symbols heading keeps only Select All and Deselect All; the Custom row and the Symbols heading carry no Import Part button; tooltip, shortcut text, enabled state and busy reasons of both buttons are today's; File > Import Part... (Ctrl+I) and drag and drop stay; the Library collection box has no button row; the window's minimum width does not grow"
    status: failed
    reason: "Not built. main_window.py 1090-1105 still builds the 18-20 / A7 arrangement: _import_part_action drives a QToolButton on the Custom group row (library_table.set_import_action, _place_import_button 135-187, _import_row_btn in the Status column) with _import_fallback beside the Symbols heading when there is no Custom row, and _rescan_btn is added with add_symbols_heading_widget next to Select All and Deselect All. The empty-collection page still carries its own _empty_import_button (1131). No action-bar widget, no green style and no text 'Import Part into Custom' exists in kicad_lib_manager/. The 18-20 behaviour is correct as built (the A7 truth 18-20 carried is verified, see truth 13), but it is superseded by this decision."
    artifacts:
      - path: "kicad_lib_manager/main_window.py"
        issue: "Rescan at the Symbols heading (1101-1104), Import Part set on the tree (1105), _empty_import_button on the empty page (1128-1133); no action bar between the project box and the trees"
      - path: "kicad_lib_manager/widgets/library_table.py"
        issue: "set_import_action, import_button, _make_import_button, _place_import_button, _import_row_btn, _import_fallback, _IMPORT_COLUMN: the row and heading Import Part machinery that A11 removes"
    missing:
      - "An action bar (QHBoxLayout widget, no group box) added after the KiCad project box and before the list stack: left a QPushButton '+ Import Part into Custom...' with the same default action state as _import_part_action (enabled state, tooltip Import a vendor package (Ctrl+I), the catalog wait text), green filled style with a 4.5:1 contrast and the normal disabled look; right the Rescan button moved out of the Symbols heading"
      - "Remove the Custom row button, the heading fallback button and library_table's set_import_action / import_button / _place_import_button machinery; remove the empty page's own Import Part button (the bar is visible above that page); the page text keeps pointing at Import Part"
      - "The window minimum width does not grow (tests/test_main_window_project.py test_layout_fits_at_900_by_600 and the heading tests are rewritten for the bar)"
      - "Update the tests of 18-20 that find the buttons on the Custom row, at the heading or on the empty page (tests/test_library_table_widget.py test_import_button_on_the_custom_row, tests/test_main_window_project.py, tests/test_main_window_root.py)"
      - "CLAUDE.md GUI Behavior, the User Guide and its pictures say where the buttons are; the owner looks at the new bar (replaces the 18-20 D6 size-and-place check)"
  - truth: "A12 / G3 (extends A8): while the ticks are locked the check boxes of both trees are drawn greyed (the disabled look of a check box); the library names, sources and status keep their normal colours and stay readable; the right-click menu, selection, scrolling and expand/collapse keep working; unlocking restores the normal look"
    status: failed
    reason: "Not built. library_table.set_ticks_locked / _lock_row (189-238) only remove ItemIsUserCheckable and set the tooltip; the docstring says outright 'the rows stay enabled, so the check marks stay drawn' and 18-21 left greying to discretion (A8). There is no item delegate, no per-row disabled state and no custom check-box painting in library_table.py (grep for ItemDelegate, paint, greyed returns nothing; the only setEnabled is the context-menu action at line 724). The owner look 18-25 step 3 saw the locked ticks drawn as normal ones: 'The ticks are not grayed.'"
    artifacts:
      - path: "kicad_lib_manager/widgets/library_table.py"
        issue: "_lock_row changes the flag and the tooltip only; the check mark is drawn as an enabled one"
    missing:
      - "A way to draw only the check box greyed while locked, with names, sources and status in their normal colours: for example an item delegate on column 0 that paints the indicator with the State_Enabled flag cleared (the text drawn normally), or a per-item decoration, not setDisabled on the row (that would grey the text and stop selection and the context menu)"
      - "Unlocking restores the normal look; the lock survives every populate (as the A8 lock does); the add-on group stays untouched"
      - "A test that reads the painted state or the delegate's option for a locked and an unlocked row, and that the text colours are unchanged"
      - "CLAUDE.md and the User Guide say the ticks look greyed while they cannot be changed"
deferred: []
human_verification: []
---

# Phase 18: Project-Local Table Model Verification Report (second re-verification)

**Phase Goal:** Generate Tables writes the library tables into the KiCad project the user picked, never into KiCad's global tables, and the user can see which project and which table model apply
**Verified:** 2026-12-02
**Status:** gaps_found
**Re-verification:** Yes, after the second gap round (plans 18-20 to 18-25); previous status gaps_found, 12/25

The phase goal is achieved in the code and nothing regressed. Eleven of the thirteen gap truths of the previous report are closed with code evidence and tests. The phase stays `gaps_found` for three owner findings and decisions from the 18-25 owner look (UI-SPEC amendment 3), which are not built, and which I confirmed against the code:

1. **A13 / G1.** The KiCad-open check still reads `tasklist` only. The retry of 18-24 (A9a) exists but did not hold at the owner look. A9a is therefore marked failed by the owner look and superseded by A13.
2. **A11 / G2.** The Import Part and Rescan action bar does not exist. The 18-20 placement (Import Part on the Custom row, Rescan at the Symbols heading) is what the code does today. 18-20 built what A7 asked for, so its truth is verified as built, but A11 replaces it.
3. **A12 / G3.** The locked ticks are not drawn greyed.

None of the three reopens the picked-project guarantee or the never-global guarantee. The owner look 18-25 confirmed the real global lists byte-identical before and after (steps 1 and 7).

I did not run the GUI and I did not read or write the real KiCad config. The re-review findings of round 2 are not reviewed yet; a code review of rounds 2 and 3 together will run after round 3, so none is recorded here.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | SC1: Generate Tables writes `sym-lib-table` and `fp-lib-table` into the picked project's folder; KiCad's global tables are unchanged | VERIFIED | `_on_generate` runs `kicad_project.check_write`, then `write_project_tables` (main_window.py 3366 on); the table writer refuses a settings folder (`table.global_folder`). Owner look 18-19 and 18-25 steps 1 and 7: the two real global lists keep the same SHA-256 values. |
| 2 | SC2: the project box shows which project it is, warns when the folder has no `.kicad_pro`, keeps recent projects | VERIFIED | `_project_box_reason`, `state_line`, line A and line B in `_build_ui` (1091-1150 area); `box_labels` and `remembered_projects` in kicad_project.py. Owner look 18-25 steps 2 and 3. |
| 3 | SC3: after a library leaves the collection the next Generate drops it from the project's tables and the log names it | VERIFIED (carried) | Unchanged since the previous report; the quick suite passes (tests/test_write_tables.py, tests/test_table_merge.py). |
| 4 | SC4: Generate states the table model, the User Guide explains it, the app warns when KiCad's global tables also list a managed library | VERIFIED (carried) | Line B (`_MODEL_LINE_TEXT`), the User Guide section, `shadow_issue`; unchanged since the previous report and covered by the passing suite. |
| 5-12 | The eight earlier gap truths (CR-01 ticks of the written project; pending tick read consumed; no GUI-thread disk access in the box handlers; Generate disabled for an unusable folder; two group boxes with the source sentence; one overridable dialog route; Install Part checks the project only when a row changes; dead code gone) | VERIFIED (carried, regression check) | The code paths named in the previous report still exist (`_ticks_for` guard in `_on_generate`, `_refresh_generate_controls`, `_notify` as the single caller of `notify.show_outcome` at main_window.py 3335, only one occurrence). Quick suite green. |
| 13 | A7 as 18-20 built it: the collection box has no button row; Import Part... on the Custom row (beside the Symbols heading with no Custom row, under the empty page text); Rescan beside Select All / Deselect All; one `_import_part_action` for all of them | VERIFIED as built, SUPERSEDED by A11 | `_build_ui` 1007-1105: the box holds the folder line, the source sentence and the checkout banner only; `set_import_action` / `_place_import_button` in library_table.py 135-187; `_rescan_btn` at the heading 1101-1104. Excluded from the score, replaced by truth 25. |
| 14 | A8: no usable project locks both trees' ticks, disables Select All / Deselect All, tooltip `Pick a KiCad project first: the ticks are the libraries of that project.` (`Checking the folder...` while checking); typed text keeps the ticks editable; scroll, expand, select and the right-click menu keep working | VERIFIED | `_TICKS_LOCKED_TEXT` (main_window.py 202); `_project_box_reason` (1782-1795) feeds both Generate and `_refresh_tick_lock` (1797-1822), which calls `LibraryTableWidget.set_ticks_locked`; `_lock_row` removes `ItemIsUserCheckable` (mouse, Space and double-click alike), rows stay enabled; typed unconfirmed text gives reason "" and so no lock. Owner look 18-25 step 3: a click on a tick changes nothing, the buttons are greyed with the tooltip, expand and right-click work, step 4: ticks change again after picking board. |
| 15 | A9a: the KiCad-open check does not count a slow process list as unreadable right after KiCad starts | FAILED (owner look), superseded by A13 | The retry exists (kicad_process.py 49-66, tests `test_strict_check_reads_once_more_after_a_failed_read`, `test_strict_check_gives_none_after_two_failed_reads`, `test_every_strict_caller_uses_the_retrying_check`; busy cursor in `_busy_cursor`, main_window.py 693 and 3369). But the owner look 18-25 step 5 still got the could-not-check box: `tasklist` stalls longer than 5 s while KiCad starts and both reads fall inside the stall. See gap 1. |
| 16 | A9b: Add This Library / Reinstall This Library that cannot go ahead shows its reason on the licence page and in one dialog over the catalog window titled after the job | VERIFIED | `_notify_plan_refusals` (catalog_dialog.py 2398-2407) is called from `_on_planned` (2395) and `_on_kicad_planned` (2465) after `_enter_page("licence")`; severity is error when any refusal is an error; the git flow's KiCad-open advice is not a refusal and a plan with none shows nothing. No usable Git: Add and Reinstall are disabled with the reason and the handlers start no job (test `test_no_usable_git_blocks_add_and_reinstall_before_a_plan`, tests/test_catalog_dialog_add.py 1277; `test_licence_page_refusals_show_one_dialog` 1296). |
| 17 | A9c: the start log line names the folder source with the A1 sentence, not the old tag | VERIFIED | `_log_root` (main_window.py 701-704): `Library folder: {path}` plus `. {sentence}` from `_SOURCE_SENTENCES` (the same mapping the box uses, 1161); `Source.value` is now documented as internal (collection.py 95-100) and is no longer logged. |
| 18 | WR-01: a dropped file's box and the import window come after the drop, so Explorer is not held by a modal loop | VERIFIED | `dropEvent` (2564-2586) calls `event.acceptProposedAction()` / `event.ignore()` and defers `_open_import` and the ignored-drop box with `QTimer.singleShot(0, self, ...)` (`_drop_ignored` 2588-2595); no `exec()` is reached inside `dropEvent`. |
| 19 | WR-02: the path-variable question and dialog open over the catalog window (or the migration window) that started the step | VERIFIED | `_sync_path_vars(origin=None, requested=False)` (3043) stores `_path_var_origin`; `_confirm_path_var_changes` sets `_question_parent` from it (2971); `_notify_issues(..., origin=self._path_var_origin)` (3105-3112); callers pass the window: catalog button `origin=d, requested=True` (3553), `_offer_catalog_path_vars` `origin=self._catalog` (4021), migration Generate `origin=origin` (3450); cleared by `_end_path_var_step`. |
| 20 | WR-03: a path-variable step that cannot run does not open a second dialog after every Generate Tables / Install Part | VERIFIED | Dialog only when `_path_var_requested or _path_var_asked` (main_window.py 3105-3112); the unasked offer's warnings (`config.dir_not_found`, `config.not_found`, `config.worktree_refused`) stay in the log via `_log_issues`. The owner's 18-19 question (offer after an up-to-date Generate) is answered by the plan: the question is asked only when a variable would change, so nothing is shown. |
| 21 | WR-04: a failed Discard Download / Keep Current Version shows one dialog; a closing window or folder switch stays log-only | VERIFIED | `_on_discarded` (catalog_dialog.py 2790-2800) and `_on_update_discarded` (3026-3033) call `_notify_failure(self._failure_kind(), text, Severity.ERROR)` before `_leave_pages` clears the flow; `_release_download` (2804-2823) only logs. |
| 22 | IN-01: the User Guide sentence about refused switches reads correctly | VERIFIED | help_dialog.py 160-161: `...while a scan runs, "` then `"while the import window or the migration window is open, ..."`, with the space. |
| 23 | IN-02: `_ticks_for` is reset on a library-folder switch | VERIFIED | `_switch_root` sets `self._ticks_for = None` and `self._ticks_pending = False` (main_window.py 1287-1288). |
| 24 | IN-03: two recent projects with the same name and the same parent folder name read differently | VERIFIED | `box_labels` (kicad_project.py 454-487) takes the shortest trailing part of the parent folder that no other item of that name shares, the whole folder as last resort; data and tooltip unchanged. |
| 25 | IN-04: an outcome dialog does not stay behind as a hidden child of its parent | VERIFIED | `notify.show_outcome` calls `box.deleteLater()` in a `finally` after `exec()` (notify.py 62-67). |
| 26 | A11 / G2: the Import Part and Rescan action bar replaces the A7 placement | FAILED | Gap 2. |
| 27 | A12 / G3: locked ticks are drawn greyed, names and status readable | FAILED | Gap 3. |

(Truths 26 and 27 and the A13 failure of truth 15 are the three recorded gaps. Truth 13 is excluded from the score because A11 replaced it by decision; truth 15 is the A9a/A13 truth, one entry.)

**Score:** 23/26 truths verified (4 ROADMAP criteria, 8 earlier gap truths, 11 round-2 truths); 3 failed (A9a/A13, A11, A12); truth 13 superseded and not counted; 0 present-but-behavior-unverified.

### Deferred Items

None. Phase 19 (Menu Regroup) moves menu items and does not touch the action bar, the tick drawing or the process-list read; Phases 20 and 21 (Python minimum, installer) do not either.

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `kicad_lib_manager/kicad_project.py` | shared check, labels | VERIFIED | `box_labels` unique labels (IN-03); `check_write`, `shadow_issue`, `split_issue` unchanged |
| `kicad_lib_manager/widgets/notify.py` | the one outcome dialog, box deleted | VERIFIED | 67 lines; `deleteLater` in `finally` |
| `kicad_lib_manager/widgets/library_table.py` | tick lock, Import Part on the Custom row | VERIFIED as built; A11 removes the Import Part part; A12 needs a greyed drawing | `set_ticks_locked` 189; no delegate |
| `kicad_lib_manager/widgets/catalog_dialog.py` | dialog for every failed or refused job | VERIFIED | `_notify_plan_refusals` and the two discard handlers |
| `kicad_lib_manager/main_window.py` | wiring | VERIFIED for A8, A9b/c, WR-01..03, IN-02; MISSING the action bar (A11) | |
| `kicad_lib_manager/kicad_process.py` | Toolhelp snapshot, tasklist fallback | STUB for A13 | tasklist / ps only |
| Action bar widget | A11 | MISSING | |
| Greyed tick drawing | A12 | MISSING | |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `_resolve_project` result | tick boxes, Select All, Deselect All | `_show_project` -> `_refresh_generate_controls` -> `_refresh_tick_lock` -> `LibraryTableWidget.set_ticks_locked` | WIRED | A8; closed since the previous report |
| `_on_planned` / `_on_kicad_planned` | outcome dialog | `_notify_plan_refusals` -> `_notify_failure` -> `notify.show_outcome` (one call site) | WIRED | A9b |
| catalog window / migration window | path-variable question and dialog | `origin` through `_sync_path_vars`, `_confirm_path_var_changes`, `_notify_issues` | WIRED | WR-02 |
| `dropEvent` | import window / ignored-drop box | `QTimer.singleShot(0, self, ...)` | WIRED | WR-01 |
| `kicad_running_strict` | process list | tasklist / ps only | PARTIAL | no Toolhelp snapshot (gap 1) |
| `_import_part_action` | action bar button | none | NOT_WIRED | the bar does not exist (gap 2) |
| locked tick | greyed check box | none | NOT_WIRED | gap 3 |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| tick lock | `reason` | `_project_box_reason` (resolved project state, `_project_check`, box text) | yes | FLOWING |
| written ticks | `lib.selected` guarded by `_ticks_for` | scan plus read-back; reset on a switch | yes | FLOWING |
| KiCad-open result | `names` | `tasklist` / `ps` subprocess (5 s limit, one retry) | yes, but unreliable while KiCad starts | PARTIAL (gap 1) |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Quick suite | `env/Scripts/python.exe -m pytest -q -p no:cacheprovider` | 6223 passed, 4 skipped (3 symlink-privilege, 1 real-config), 43 corpus deselected, 267 s | PASS |
| Full suite and skip budget | orchestrator at d2f8297 | 6506 passed, 5 skipped, skip budget OK; only planning docs changed since | PASS (carried) |
| Toolhelp reader present | `grep -rn "Toolhelp\|CreateToolhelp32Snapshot\|Process32"` over the repo | matches only `.planning/` files | FAIL (gap 1) |
| Action bar present | `grep -rn "Import Part into Custom"` over `kicad_lib_manager/` | no match | FAIL (gap 2) |
| Greyed lock drawing | `grep` for `ItemDelegate`, `paint`, `greyed` in library_table.py | no match | FAIL (gap 3) |
| Debt markers | `grep -E "\b(TBD\|FIXME\|XXX)\b"` over the eight code files | no match | PASS |

The green suite does not contradict the gaps: no test asserts A11, A12 or A13, and the existing tests pin the 18-20 placement and the tasklist-only read.

### Probe Execution

No probes declared for this phase. Step 7c skipped.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| TBL-03 | 18-01, 02, 06, 07, 09, 11, 14, 16..19 and the gap plans | project-local tables, never global | SATISFIED | truths 1, 5 |
| TBL-04 | 18-04, 05, 07, 09..12, 19..21 | project box shows the project, warns, keeps recents | SATISFIED for the requirement text; A11 layout decision open | truths 2, 14 |
| TBL-05 | 18-03, 14, 19 | removed library drops out and is logged | SATISFIED | truth 3 |
| TBL-06 | 18-01, 03, 05, 12..19 | table model stated at Generate and in the User Guide | SATISFIED | truth 4 |
| TBL-07 | 18-03, 06, 14, 18, 19 | warn when global tables also list a managed library | SATISFIED | truth 4 |

REQUIREMENTS.md still shows TBL-03..TBL-07 as `[x]` and `Complete` in its traceability table, while 18-25-SUMMARY.md says they "stay open" ("not marked complete again: step 5 failed"). The file and the summary disagree; the orchestrator should decide whether to reset them to Pending until the third gap round closes. TBL-01 and TBL-02 do not exist in REQUIREMENTS.md or ROADMAP.md; the phase's IDs are exactly TBL-03 to TBL-07, and no requirement is orphaned.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| kicad_lib_manager/kicad_process.py | 29-36 | process names read through a subprocess whose cost grows while KiCad starts | WARNING | false "could not check" on a real Generate press (gap 1) |
| kicad_lib_manager/widgets/library_table.py | 189-238 | lock changes flags and tooltip only | WARNING | locked ticks look editable (gap 3) |
| TBD / FIXME / XXX debt markers | covered code files | none found | | |

### Human Verification Required

None open as a status driver. After the third gap round the owner repeats look step 5 (Generate right after KiCad starts) and looks at the new action bar and the greyed ticks; those are owner checks of already-recorded gaps, not new items.

### Gaps Summary

The goal is met and nothing regressed. The next gap round has three items, matching UI-SPEC amendment 3:

1. **A13 / G1 (blocker for the A9a truth):** `kicad_process.py` needs the Toolhelp snapshot as the first reader with tasklist and its retry as the fallback; the strict check keeps None-on-failure.
2. **A11 / G2:** the action bar, with the 18-20 row, heading and empty-page Import Part machinery removed and its tests rewritten.
3. **A12 / G3:** greyed check boxes while locked, names and status readable.

Group 2 and 3 both touch `library_table.py` and its tests; group 1 stands alone. CLAUDE.md, the User Guide and its pictures follow all three. The re-review findings of rounds 2 and 3 are covered by the combined code review that runs after round 3.

---

_Verified: 2026-12-02_
_Verifier: Claude (gsd-verifier)_
