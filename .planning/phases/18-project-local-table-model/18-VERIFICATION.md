---
phase: 18-project-local-table-model
verified: 2026-12-02T18:00:00Z
status: gaps_found
score: 12/25 must-haves verified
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
  - kicad_lib_manager/collection.py
  - kicad_lib_manager/kicad_process.py
  - kicad_lib_manager/kicad_project.py
  - kicad_lib_manager/main_window.py
  - kicad_lib_manager/table_generator.py
  - kicad_lib_manager/widgets/catalog_dialog.py
  - kicad_lib_manager/widgets/help_dialog.py
  - kicad_lib_manager/widgets/import_dialog.py
  - kicad_lib_manager/widgets/library_table.py
  - kicad_lib_manager/widgets/migration_dialog.py
  - kicad_lib_manager/widgets/notify.py
covered_digest: "v4:sha256:6e15cd6c05583d2327660ca0843920357e9597588e79a8ea23a0064ee73bd3dc"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: gaps_found
  previous_score: 4/9
  gaps_closed:
    - "CR-01: the project written is the project picked, with its own ticks (_on_generate guard, main_window.py 3279-3287)"
    - "WR-01 (first review): _ticks_pending consumed by every worker end and cleared for a non-project (_finish_scan 1930-1937, 1515, 1539, 1557)"
    - "Finding 6a / WR-02: no GUI-thread disk access in the box handlers, no 'Existing ... table found' lines (_log_existing_tables removed; _use_destination resolves off-thread)"
    - "Finding 6b / A2: Generate Tables and Ctrl+G disabled for an unusable folder (_refresh_generate_controls 1741-1770)"
    - "Finding 6c / A1: two group boxes, Change Folder... removed, source sentence, Select All and Deselect All at the Symbols heading, line A under the project box"
    - "Finding 6d / finding 9 / A4: one overridable _notify / notify.show_outcome, 'done with warning' switch, tests record the dialogs (autouse fixture)"
    - "WR-04 (first review): Install Part checks the project only when a row is added or repointed (dry run, main_window.py 2370-2381)"
    - "WR-03, IN-01..IN-05 (first review): dead prune code removed, no remember after a failed write, wrappers removed, non-projects not stored, pin resolves the box, typed missing .kicad_pro is MISSING"
  gaps_remaining:
    - "A7 collection box layout (Import Part on the Custom row, Rescan at the Symbols heading)"
    - "A8 ticks locked with no project"
    - "A9 process-list limit, catalog plan-time refusal dialog, start log wording"
    - "WR-01..WR-04 and IN-01..IN-04 of the re-review"
  regressions: []
gaps:
  - truth: "A7: the Library collection box holds only the folder line, the source sentence and the warnings; Import Part... is a small button on the Custom group row of the Symbols tree (beside the Symbols heading when there is no Custom row); Rescan sits beside Select All and Deselect All at the Symbols heading"
    status: failed
    reason: "Not built (owner decision from the 18-19 look). main_window.py 1004-1014 still builds a collection_actions row with _import_btn and _rescan_btn inside _collection_box, right-aligned. library_table.py has no per-row Import Part button; only _select_all_btn and _deselect_all_btn are added with add_symbols_heading_widget (main_window.py 1082-1087)."
    artifacts:
      - path: "kicad_lib_manager/main_window.py"
        issue: "collection_actions QHBoxLayout with Import Part... and Rescan inside the Library collection box (1004-1014); _refresh_busy_controls and the focus code (1339) refer to _import_btn and _rescan_btn in that place"
      - path: "kicad_lib_manager/widgets/library_table.py"
        issue: "no Import Part button on the Custom group row, no Rescan beside Select All"
    missing:
      - "Remove collection_actions from the Library collection box; the box is the folder line alone when there is no source sentence and no warning"
      - "Import Part... as a small button on the Custom group row of the Symbols tree (item widget or flat button; must not change the row's tick or expand behaviour), or beside the Symbols heading when there is no Custom row; same enabled state, tooltip and busy reasons as today; File > Import Part..., Ctrl+I and drag and drop stay"
      - "Rescan beside Select All and Deselect All at the Symbols heading; Ctrl+Shift+R, menu entry, enabled state and busy reasons unchanged"
      - "CLAUDE.md, the User Guide and its pictures follow the new layout; tests that find the buttons in the collection box are updated"
  - truth: "A8: with no usable project in the box (empty, Checking the folder..., missing, KiCad's global folder, no .kicad_pro, several, a typed .kicad_pro that does not exist) the tick boxes of both trees cannot be changed and Select All / Deselect All are disabled, with the tooltip 'Pick a KiCad project first: the ticks are the libraries of that project.' ('Checking the folder...' while checking); typed unconfirmed text keeps the ticks editable; trees still scroll, expand, select and keep the right-click menu"
    status: failed
    reason: "Not built. grep for 'Pick a KiCad project first' finds nothing in kicad_lib_manager/ or tests/. library_table.py has no lock on the tick flags. main_window.py 1710-1718 disables Select All / Deselect All only for a scan or catalog busy reason, not for a project state."
    artifacts:
      - path: "kicad_lib_manager/widgets/library_table.py"
        issue: "no way to lock the check boxes of both trees; no tooltip for the tick column"
      - path: "kicad_lib_manager/main_window.py"
        issue: "_refresh_generate_controls (1741-1770) computes the no-project reason but does not drive the tick lock or Select All / Deselect All"
    missing:
      - "A LibraryTableWidget method to lock and unlock the tick boxes (keep scroll, expand, select, right-click menu, check marks visible or greyed)"
      - "Drive it, Select All and Deselect All from the same reason as Generate (empty, checking, unusable folder); typed unconfirmed text and busy reasons unchanged"
      - "Tooltip of the tick column, Select All and Deselect All (A10 copy); tests; CLAUDE.md and the User Guide"
  - truth: "A9a: the KiCad-open check does not count a slow process list as unreadable right after KiCad starts (longer limit or one retry), and the GUI stays responsive while it waits"
    status: failed
    reason: "Not built. kicad_process.kicad_running_strict (kicad_process.py 31-36) runs tasklist or ps once with timeout=5 and returns None on a timeout; no retry. The owner saw the 'could not check whether KiCad has this project open' refusal on the first press while KiCad was loading (18-19 step 5)."
    artifacts:
      - path: "kicad_lib_manager/kicad_process.py"
        issue: "single read, fixed 5 s limit, no retry"
      - path: "kicad_lib_manager/kicad_project.py"
        issue: "check_write / judge_lock read the process list on the GUI thread at a Generate press (a longer wait must not freeze the window)"
    missing:
      - "A longer limit or one retry in the process-list read (decide whether the catalog's strict check shares it)"
      - "Keep the GUI responsive while Generate waits (off-thread check or a bounded wait); tests with a fake runner that times out once"
  - truth: "A9b: Add This Library / Reinstall This Library on a library that cannot go ahead (KiCad open at the plan, no usable Git, not enough free space) shows its reason on the licence page and, per A4, in one dialog over the catalog window titled after the job (Add Library, Reinstall Library)"
    status: failed
    reason: "Not built. catalog_dialog.py _on_planned (2388-2394) and _on_kicad_planned (2435-2446) only call show_plan / show_package_plan; the refusals (plan.refusals, catalog_pages.py 1050-1055) reach the page only. _notify_failure is not called on either path (callers at 2229, 2233, 2245, 2262, 2590, 2684, 2721, 2829, 3156 only)."
    artifacts:
      - path: "kicad_lib_manager/widgets/catalog_dialog.py"
        issue: "_on_planned and _on_kicad_planned show no dialog for a refused plan"
    missing:
      - "In both handlers, when the plan carries refusals, call _notify_failure once (title from _ACTION_TITLES: Add Library / Reinstall Library) before entering the page; one box per job"
      - "Tests that the dialog recorder holds one call for each refusal kind (KiCad open, no Git, no free space) and none for an accepted plan"
  - truth: "A9c: the start log line names the library folder source with the A1 sentence wording instead of the old tag"
    status: failed
    reason: "Not built. main_window._log_root (682-691) logs f\"Library folder: {self._root} ({self._source.value})\" and Source.value in collection.py 97-100 is still 'set by --library-root', 'set by KICAD_LIBMGR_ROOT', 'your choice', \"KiCad's folder\"."
    artifacts:
      - path: "kicad_lib_manager/main_window.py"
        issue: "_log_root uses Source.value"
      - path: "kicad_lib_manager/collection.py"
        issue: "Source values are the old tag texts"
    missing:
      - "Log the source with the _SOURCE_SENTENCES wording (or a derived phrase) so it no longer reads as a tag; update the tests that assert the old line; CLAUDE.md"
  - truth: "WR-01 (re-review): a drop that is ignored shows its dialog after the drop ends, so the drag source (Explorer) is not held by a modal loop inside dropEvent"
    status: failed
    reason: "Confirmed in code. dropEvent (main_window.py 2505-2525) calls _drop_ignored, which calls _notify -> notify.show_outcome -> box.exec() (notify.py 62) before event.ignore(). Tests replace show_outcome with a recorder (tests/conftest.py 621-634), so no test can see the blocking."
    artifacts:
      - path: "kicad_lib_manager/main_window.py"
        issue: "_drop_ignored (2527-2530) shows the box synchronously inside the drop"
    missing:
      - "Call event.ignore() first and show the box on the next loop turn (QTimer.singleShot(0, ...)); tests process events once before reading the recorder"
  - truth: "WR-02 (re-review): the path-variable dialog started from the catalog window (Set Path Variables... button, the offer after an Add or Reinstall) opens over the catalog window"
    status: failed
    reason: "Confirmed. _sync_path_vars() takes no origin (main_window.py 2968); the catalog button connects lambda _id: self._sync_path_vars() (3452) and _offer_catalog_path_vars calls self._sync_path_vars() (3919); _on_path_var_check calls _notify_issues without origin (2991-3017), so _dialog_parent returns the main window."
    artifacts:
      - path: "kicad_lib_manager/main_window.py"
        issue: "no origin carried through the path-variable step"
    missing:
      - "Carry an origin through _sync_path_vars / _on_path_var_check (catalog button and catalog offer pass the catalog window), clear it when the step ends; test the dialog parent"
  - truth: "WR-03 (re-review): a path-variable step that cannot run (KiCad settings not found, kicad_common.json missing, library folder is a git worktree) does not open a second dialog after every Generate Tables and new-library Install Part"
    status: failed
    reason: "Confirmed. _sync_path_vars() runs unconditionally at the end of _on_generate (3350) and after Install Part (2305-2307); sync_kicad_path_vars returns WARNING config.dir_not_found / config.not_found / config.worktree_refused (library_scanner.py 141-148, 313-332) and _notify_issues is called with done_codes=('config.kicad_running',) only (3017), so each of those is a dialog. The 18-19 owner finding ('the Change KiCad path variables? offer followed a Generate that wrote nothing') is the same area; the code comment at 3347-3349 says the offer is deliberately independent of the table write."
    artifacts:
      - path: "kicad_lib_manager/main_window.py"
        issue: "second box 'KiCad Path Variables' on every Generate when the step cannot run"
    missing:
      - "Treat the three 'could not run' codes as done-with-a-warning (switchable) or fold them into the Generate / Install dialog; decide with the owner whether the offer should follow a Generate that wrote nothing"
  - truth: "WR-04 (re-review): a failed Discard Download or Keep Current Version (the downloaded copy cannot be deleted) shows a dialog like every other failed catalog job"
    status: failed
    reason: "Confirmed. catalog_dialog.py _on_discarded (2776-2790), _release_download (2802) and _on_update_discarded (3011-3016) log LOG_DISCARD_FAILED at error level and call _leave_pages with no _notify_failure; the copy stays in staging until the next start."
    artifacts:
      - path: "kicad_lib_manager/widgets/catalog_dialog.py"
        issue: "LOG_DISCARD_FAILED at 2780 and 3013 without a dialog"
    missing:
      - "Call _notify_failure(self._failure_kind(), text, Severity.ERROR) in _on_discarded and _on_update_discarded before _leave_pages (not in _release_download, which runs from closeEvent and a folder switch)"
  - truth: "IN-01 (re-review): the User Guide sentence about refused switches reads correctly"
    status: failed
    reason: "Confirmed. help_dialog.py 160-161 joins two literals as '...while a scan runs,while the import window...' (missing space)."
    artifacts:
      - path: "kicad_lib_manager/widgets/help_dialog.py"
        issue: "missing space after 'runs,'"
    missing:
      - "Add the space; a text test on the joined sentence"
  - truth: "IN-02 (re-review): _ticks_for is reset when the library folder changes"
    status: failed
    reason: "Confirmed. _switch_root (main_window.py 1230-1265) empties the trees and sets _scan_result = None but leaves _ticks_for and _ticks_pending alone; _read_ticks_for (2211) and the Generate guard (3281) then treat the old project as the source of the (empty) ticks."
    artifacts:
      - path: "kicad_lib_manager/main_window.py"
        issue: "_ticks_for survives a folder switch"
    missing:
      - "Set self._ticks_for = None and self._ticks_pending = False in _switch_root; a test that picks the same project after a switch with an empty box"
  - truth: "IN-03 (re-review): two recent projects with the same name and the same parent folder name read differently in the box"
    status: failed
    reason: "Confirmed. kicad_project.box_labels (454-473) uses f\"{name} ({file.parent.name or file.parent})\" for every colliding item, so C:\\work\\proj\\board.kicad_pro and D:\\old\\proj\\board.kicad_pro both read 'board (proj)'."
    artifacts:
      - path: "kicad_lib_manager/kicad_project.py"
        issue: "labels can still collide after the parent-name step"
    missing:
      - "When a bracketed label is still not unique, use the whole parent folder for the colliding labels; a test with two same-named parents"
  - truth: "IN-04 (re-review): an outcome dialog does not stay behind as a hidden child of its parent window after it closes"
    status: failed
    reason: "Confirmed. notify.show_outcome (notify.py 54-62) creates QMessageBox(parent), calls exec() and never deletes it (no WA_DeleteOnClose, no deleteLater), so every box of a long session lives until the parent window is destroyed. (The review cites notify.py lines 619-627; the file has 62 lines and the call is at line 62.)"
    artifacts:
      - path: "kicad_lib_manager/widgets/notify.py"
        issue: "box never deleted"
    missing:
      - "box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose) before exec(), or box.deleteLater() after it; a test on the real function (dialogs.real) that the parent has no child box afterwards"
deferred: []
human_verification: []
---

# Phase 18: Project-Local Table Model Verification Report (re-verification)

**Phase Goal:** Generate Tables writes the library tables into the KiCad project the user picked, never into KiCad's global tables, and the user can see which project and which table model apply
**Verified:** 2026-12-02
**Status:** gaps_found
**Re-verification:** Yes, after gap closure plans 18-09 to 18-19 (previous status gaps_found, 4/9)

The phase goal is achieved in the code. All four ROADMAP success criteria hold, and all eight gap truths of the earlier report are closed with code evidence. The phase still has `gaps_found` because the orchestrator asked that the owner decisions of amendment 2 (A7, A8, A9) and the open items of the re-review (WR-01..04, IN-01..04) be recorded as gaps; I checked each against the code and each is real and not built or not fixed. None of them reopens the picked-project guarantee or the never-global guarantee. They are layout, locking, a dialog, a timeout and polish gaps, plus two small hazards (a modal box inside `dropEvent`, a second path-variable box).

The earlier report carried 9 truths; this one carries 25 (4 roadmap, 8 earlier gap truths, 13 open gap truths). The earlier "A7 to A10" items are not code defects: they are decisions taken after the 18-19 look, so they were never part of any plan.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | SC1: Generate Tables writes `sym-lib-table` and `fp-lib-table` into the picked project's folder; KiCad's global tables are unchanged | VERIFIED | `_on_generate` goes through `kicad_project.check_write`, then `write_project_tables(project.folder, ...)` (main_window.py 3265-3295). `write_project_tables` refuses a settings folder with `table.global_folder` (table_generator.py 373). The old whole-table wrappers `write_tables` / `add_library_entries` are gone (no definition left). Owner look 18-19 steps 1 and 7: real global lists byte-identical, same two SHA-256 hashes. |
| 2 | SC2: the project box shows which project it is, warns when the folder has no `.kicad_pro`, keeps recent projects | VERIFIED | `_resolve_project` off-thread with a newest-answer guard (1505-1560); line A (`state_line`, kicad_project.py 202-214), line B (`_MODEL_LINE_TEXT`, main_window.py 202); recent list of up to 10 `.kicad_pro` paths via `remembered_projects`. Owner look step 2 and 3. |
| 3 | SC3: after a library leaves the collection the next Generate drops it from the project's tables and the log names it (TBL-05) | VERIFIED | `table.removed_gone` (warning) and `table.removed_unticked` (info) in table_generator.py 404, 412; tests in `tests/test_write_tables.py`, `tests/test_table_merge.py` pass in the quick run. |
| 4 | SC4: Generate states the table model, the User Guide explains it, the app warns when KiCad's global tables also list a managed library (TBL-06, TBL-07) | VERIFIED | Line B and its tooltip; User Guide section in help_dialog.py; `shadowed_names` / `shadow_issue` (kicad_project.py 375-390) read every version folder and never write; owner look step 4 saw the shadowing dialog for Atomic_LED. |
| 5 | (earlier gap 1, CR-01) the project written is the project picked, with its own ticks | VERIFIED | `_on_generate` 3279-3287: when `project.file` differs from `_ticks_for` it applies the project's ticks, repopulates, writes nothing and returns `generate.ticks_changed` with `TICKS_CHANGED_TEXT`. `_ticks_for` is set after a successful write (3332). Generate is also disabled while the box is checked. |
| 6 | (earlier gap 2, WR-01) a pending tick read is consumed whichever worker ends and never fires at a later unrelated Rescan | VERIFIED | `_finish_scan` (1930-1937) consumes `_ticks_pending` for every worker end; `_resolve_project` (1515), `_on_project_failed` (1539) and `_on_project_resolved` (1557) clear it for a non-project. |
| 7 | (earlier gap 3, 6a / WR-02) box handlers do no disk access; no "Existing ... table found" lines; logged only through the resolved state | VERIFIED | `_log_existing_tables` has no definition or caller anywhere in `kicad_lib_manager/`; `_use_destination` (3415-3428) only sets the text and calls `_resolve_project(remember=True)`; `_on_dest_changed` just resolves. The remaining synchronous reads are user presses (`check_write` in Generate, `resolve` in `_on_setup_chooser` and the existing-library branch of `_install_tables`, 2358). |
| 8 | (earlier gap 4, 6b / A2) Generate Tables and Ctrl+G are disabled for an unusable folder, tooltip = line A's sentence | VERIFIED | `_refresh_generate_controls` (1741-1770): blank, checking (`_project_check is not None`) and a resolved non-project state for the same text give a reason that disables `_act_generate` and `_generate_btn` and becomes tooltip and status tip; the catalog wait text wins; `_show_project` calls it (1480). |
| 9 | (earlier gap 5, 6c / A1) two group boxes, no Change Folder..., source sentence, Select All / Deselect All at the Symbols heading, line A under the project box | VERIFIED | `_collection_box` (963) and `_project_box` (1019) are QGroupBoxes; no `_change_folder_btn` or "Change Folder" string left in `kicad_lib_manager/`; `_SOURCE_SENTENCES` in `_refresh_root_tag` (1129-1146); `add_symbols_heading_widget` for both buttons (1082-1087); line A in the project box (1060-1075). A7 later moves Import Part and Rescan; that is gap 1 below. |
| 10 | (earlier gap 6, 6d / A4) refusals, failures and important-warning outcomes show one dialog through one overridable method | VERIFIED | `notify.show_outcome` with `SHOW_DONE_WARNING_DIALOGS`; `MainWindow._notify` / `_notify_issues` / `_dialog_parent` (3216-3256); `_generate_stop` (3358) shows one dialog; the autouse fixture `dialogs` records every call (tests/conftest.py 621-634). The real-box hazards found are WR-01, WR-02, WR-04 below, not an absence of the mechanism. |
| 11 | (earlier gap 7, WR-04) Install Part checks the project only when a row would be added or repointed, and keeps the Generate hint otherwise | VERIFIED | `_install_tables` 2366-2381: `add_project_entries(..., dry_run=True)` first, `check_write` only when `looked.sym_written or looked.fp_written`; the `import.not_in_tables` hint branch (2406-2415) is reachable with no refusal. `dry_run` returns before any write or backup (table_generator.py 565, 587, 641, 706-719). |
| 12 | (earlier gap 8, WR-03 / IN-01..IN-05 of the first review) dead code and drifts resolved | VERIFIED | `_prune_dest_items`, `_on_dest_existence`, `_dest_check`, `_log_existing_tables`, `write_tables`, `add_library_entries` have no definition and no caller (grep over `kicad_lib_manager/`, `scripts/`, root script). `_remember_project` only `if not written.failed` (3329-3333). Non-projects are not stored (`_use_destination`). `resolve` returns `MISSING` with `file` set for a typed missing `.kicad_pro` (kicad_project.py 159-164). `_on_setup_chooser` resolves at the press. |
| 13 | A7 collection box layout, Import Part on the Custom row, Rescan at the Symbols heading | FAILED | Gap 1. |
| 14 | A8 ticks locked with no project | FAILED | Gap 2. |
| 15 | A9a process-list limit | FAILED | Gap 3. |
| 16 | A9b catalog plan-time refusal dialog | FAILED | Gap 4. |
| 17 | A9c start log wording | FAILED | Gap 5. |
| 18 | WR-01 (re-review) modal box inside `dropEvent` | FAILED | Gap 6. |
| 19 | WR-02 (re-review) path-variable dialog parent from the catalog window | FAILED | Gap 7. |
| 20 | WR-03 (re-review) second "KiCad Path Variables" box when the step cannot run | FAILED | Gap 8. |
| 21 | WR-04 (re-review) failed Discard Download / Keep Current Version has no dialog | FAILED | Gap 9. |
| 22 | IN-01 (re-review) missing space in the User Guide | FAILED | Gap 10. |
| 23 | IN-02 (re-review) `_ticks_for` not reset on a folder switch | FAILED | Gap 11. |
| 24 | IN-03 (re-review) equal labels for two same-named projects with same-named parents | FAILED | Gap 12. |
| 25 | IN-04 (re-review) outcome dialogs never deleted | FAILED | Gap 13. |

**Score:** 12/25 truths verified (0 present, behavior-unverified). The 12 verified are the 4 ROADMAP criteria plus the 8 earlier gap truths. The 13 failed truths are the items the orchestrator asked to be recorded; none is a regression.

Note on the review claims: the re-review reports "all ten earlier findings fixed". I checked CR-01, WR-01, WR-02, WR-03, WR-04, IN-01, IN-02, IN-03, IN-04, IN-05 of the first review in the code (truths 5 to 12) and they hold. The eight new findings of the re-review (WR-01..04, IN-01..04) are all reproduced by reading the code; none was a false positive. One citation is off: IN-04 names `notify.py:619-627`, the file has 62 lines.

### Deferred Items

None. No later phase covers any of these; Phase 19 (Menu Regroup) moves the library-folder menu items and does not touch the main window's tick lock, Import Part / Rescan placement, the process-list limit or the catalog dialogs.

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `kicad_lib_manager/kicad_project.py` | shared check, lock judgement, shadow and split issues, box labels | VERIFIED (IN-03 open) | `resolve` 140, `check_write` 320, `shadowed_names` 375, `shadow_issue` 390, `split_issue` 426, `box_labels` 454 |
| `kicad_lib_manager/table_generator.py` | `write_project_tables`, `add_project_entries` with dry run, global-folder guard | VERIFIED | guard at 373; dry run 550-719; no dead wrappers |
| `kicad_lib_manager/widgets/notify.py` | the one outcome dialog | VERIFIED (IN-04 open) | 62 lines; never deletes the box |
| `kicad_lib_manager/widgets/project_picker.py` | Browse on `*.kicad_pro` | VERIFIED | used by `_on_browse_dest` |
| `kicad_lib_manager/widgets/help_dialog.py` | User Guide explains the model | VERIFIED (IN-01 open) | project-local model, shadowing, stale lock |
| `kicad_lib_manager/main_window.py` | wiring | VERIFIED for the roadmap goal; gaps 1, 2, 5, 6, 7, 8, 11 | |
| `kicad_lib_manager/widgets/library_table.py` | tick lock, Import Part on the Custom row | MISSING the A7 / A8 parts | |
| `kicad_lib_manager/kicad_process.py` | process-list read with a limit and a retry | STUB for A9a | one read, 5 s |
| `kicad_lib_manager/widgets/catalog_dialog.py` | dialog for every failed or refused job | PARTIAL | `_on_planned`, `_on_kicad_planned`, discard paths have none |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `_on_generate` | `check_write` | main_window.py 3272 | WIRED | refusal logged, shown in one dialog, nothing written |
| `_on_generate` | `write_project_tables` | 3295 | WIRED | project folder only |
| `_on_generate` | tick guard (`_ticks_for`) | 3281 | WIRED | CR-01 closed |
| `_on_generate` | `shadow_issue` / `split_issue` | 3303-3318 | WIRED | read-only |
| box change | `_resolve_project` -> `_read_ticks_for` | 1505-1560, 2204-2217 | WIRED | Ctrl+G covered by the guard |
| `_resolve_project` result | Generate controls | `_show_project` -> `_refresh_generate_controls` | WIRED | A2 |
| `_resolve_project` result | tick boxes, Select All, Deselect All | none | NOT_WIRED | A8 |
| refusals | dialog | `_notify` -> `notify.show_outcome` | WIRED | catalog plan-time refusals and discard failures are not wired (gaps 4, 9) |
| catalog window | path-variable dialog | `_sync_path_vars` | PARTIAL | opens over the main window (gap 7) |
| Library collection box | Import Part, Rescan | `_import_btn`, `_rescan_btn` | WIRED but in the old place | A7 |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| line A | `self._project` | background `kicad_project.resolve` | yes | FLOWING |
| written ticks | `lib.selected` | scan result plus read-back of the project's lists, guarded by `_ticks_for` | yes | FLOWING (a folder switch leaves `_ticks_for` stale: gap 11) |
| Generate tooltip | `state_line(self._project)` | resolved state | yes | FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Quick suite | `env/Scripts/python.exe -m pytest -q -p no:cacheprovider` | 6162 passed, 4 skipped (3 symlink-privilege, 1 real-config), 43 corpus deselected, 110 s | PASS |
| Full suite (not rerun) | orchestrator, 5deaeb4 | 6445 passed, 5 skipped, skip budget OK; only planning docs changed since | PASS (carried) |
| Dead names gone | `grep` for `_log_existing_tables`, `_prune_dest_items`, `_on_dest_existence`, `_dest_check`, `write_tables`, `add_library_entries` | no definition or caller in `kicad_lib_manager/`, `scripts/`, root script | PASS |
| A8 copy present | `grep -rn "Pick a KiCad project first"` | no match in `kicad_lib_manager/` or `tests/` | FAIL (gap 2) |
| `_change_folder_btn` gone | `grep` | no match | PASS |

The green suite does not contradict the gaps: no test asserts A7, A8 or A9, and the tests replace `notify.show_outcome` with a recorder, so the real modal box inside `dropEvent` (gap 6) and the undeleted boxes (gap 13) are invisible to them.

### Probe Execution

No probes declared for this phase. Step 7c skipped.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| TBL-03 | 18-01, 02, 06, 07, 09, 11, 14, 16, 17, 18, 19 | project-local tables, never global | SATISFIED | truths 1, 5 |
| TBL-04 | 18-04, 05, 07, 09, 10, 11, 12, 19 | project box shows the project, warns, keeps recents | SATISFIED for the requirement text; A7 / A8 layout decisions open | truths 2, 8, 9 |
| TBL-05 | 18-03, 14, 19 | removed library drops out and is logged | SATISFIED | truth 3 |
| TBL-06 | 18-01, 03, 05, 12, 13, 14, 15, 16, 17, 18, 19 | table model stated at Generate and in the User Guide | SATISFIED | truth 4 |
| TBL-07 | 18-03, 06, 14, 18, 19 | warn when global tables also list a managed library | SATISFIED | truth 4 |

The plan frontmatter of all 19 plans claims only TBL-03 to TBL-07. REQUIREMENTS.md defines exactly these five (the v3.0 count is "TBL 5") and maps all five to Phase 18 as Complete. **TBL-01 and TBL-02 do not exist** in REQUIREMENTS.md or ROADMAP.md; the IDs in the request that read TBL-01 to TBL-07 should read TBL-03 to TBL-07. No requirement is orphaned and no plan claims an ID that is undefined.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| kicad_lib_manager/main_window.py | 2527-2530 | modal `box.exec()` reached from `dropEvent` before `event.ignore()` | WARNING | Explorer blocked until OK (gap 6) |
| kicad_lib_manager/main_window.py | 2968, 3017, 3452, 3919 | path-variable step without origin | WARNING | dialog over the wrong window (gap 7) |
| kicad_lib_manager/main_window.py | 3350, 2305, 3017 | unconditional `_sync_path_vars()`, "could not run" warnings are not done-codes | WARNING | second box per Generate on a machine without KiCad settings (gap 8) |
| kicad_lib_manager/widgets/catalog_dialog.py | 2780, 2802, 3013 | `error` log without dialog | WARNING | silent failure of Discard (gap 9) |
| kicad_lib_manager/widgets/notify.py | 54-62 | box never deleted | WARNING | boxes pile up (gap 13) |
| kicad_lib_manager/kicad_process.py | 32, 36 | single read, fixed 5 s limit | WARNING | false "could not check KiCad" (gap 3) |
| kicad_lib_manager/widgets/help_dialog.py | 160-161 | "runs,while" | INFO | gap 10 |
| TBD / FIXME / XXX debt markers | all covered files | none found | | |

### Human Verification Required

None open as a status driver. One item is an owner decision the 18-19 look left open, not a defect: the `Change KiCad path variables?` offer follows every Generate, also one that wrote nothing ("already up to date"). The code does this on purpose (comment at main_window.py 3347-3349: "independent of how the table writes went"). The owner asked to check whether that is intended; it belongs with gap 8 and needs an owner answer when the gap plan is written.

### Gaps Summary

The goal is met and nothing regressed. The next gap plans should take these groups, in this order:

1. **Tick lock and layout (A7, A8, A10):** one plan, because both touch `library_table.py` and the toolbar wiring of `_refresh_generate_controls`; the tick lock reuses the same no-project reason as Generate. CLAUDE.md, the User Guide and its pictures follow.
2. **Dialog hazards (WR-01 re-review, WR-02, WR-03, WR-04, IN-04, A9b):** all in the A4 mechanism: defer the drop box, carry an origin through the path-variable step, decide the done-codes of the "could not run" warnings (and the owner's question about the offer after an up-to-date Generate), dialog for failed discards and for plan-time refusals, delete the box after `exec()`.
3. **KiCad-open check (A9a):** longer limit or one retry in `kicad_process.py`, GUI stays responsive; decide whether the catalog's strict check shares it.
4. **Wording and small state (A9c, IN-01, IN-02, IN-03):** start log wording against `_SOURCE_SENTENCES`, the missing space, reset `_ticks_for` on a folder switch, unique labels for same-named projects.

---

_Verified: 2026-12-02_
_Verifier: Claude (gsd-verifier)_
