---
phase: 18-project-local-table-model
verified: 2026-12-04T13:30:00Z
status: passed
score: 29/29 must-haves verified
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
  - .planning/phases/18-project-local-table-model/18-26-PLAN.md
  - .planning/phases/18-project-local-table-model/18-26-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-27-PLAN.md
  - .planning/phases/18-project-local-table-model/18-27-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-28-PLAN.md
  - .planning/phases/18-project-local-table-model/18-28-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-29-PLAN.md
  - .planning/phases/18-project-local-table-model/18-29-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-30-PLAN.md
  - .planning/phases/18-project-local-table-model/18-30-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-31-PLAN.md
  - .planning/phases/18-project-local-table-model/18-31-SUMMARY.md
  - kicad_lib_manager/collection.py
  - kicad_lib_manager/kicad_process.py
  - kicad_lib_manager/kicad_project.py
  - kicad_lib_manager/main_window.py
  - kicad_lib_manager/widgets/catalog_dialog.py
  - kicad_lib_manager/widgets/help_dialog.py
  - kicad_lib_manager/widgets/library_table.py
  - kicad_lib_manager/widgets/notify.py
  - kicad_lib_manager/widgets/theme.py
covered_digest: "v4:sha256:9d706a1412e30124be73523025310da9fb152588d7fced0654b5bf51a510043d"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: gaps_found
  previous_score: 23/26
  gaps_closed:
    - "A13 / G1 (supersedes A9a): Toolhelp snapshot first, tasklist / ps with its retry only as the fallback (18-26; kicad_process.py 26-86, 116-137)"
    - "A11 / G2, as amended by A14: the action bar between the KiCad project box and the trees, green + Import Part into Custom... then Rescan at the same height, nothing at the right end (18-27, 18-30; main_window.py 1092-1119)"
    - "A12 / G3: locked tick boxes drawn greyed by a column-0 delegate, names and status in their normal colours (18-28; library_table.py 43-91, 162-221)"
  gaps_remaining: []
  regressions: []
deferred: []
human_verification: []
---

# Phase 18: Project-Local Table Model Verification Report (third re-verification)

**Phase Goal:** Generate Tables writes the library tables into the KiCad project the user picked, never into KiCad's global tables, and the user can see which project and which table model apply
**Verified:** 2026-12-04
**Status:** passed
**Re-verification:** Yes, after gap rounds 3 (plans 18-26 to 18-29) and 4 (plans 18-30, 18-31); previous status gaps_found, 23/26, gaps A11, A12, A13

The three gaps of the previous report are closed in the code, and A14 (amendment 4, which wins over A11 on where Rescan sits) is built as specified. The third code review's WR-01 and IN-01 to IN-04 are fixed in the code. Nothing regressed. I read the code rather than the summaries, ran the Toolhelp reader on this machine, ran the named tests for each truth, and ran the quick suite once (green). The owner looks of 18-29 (A11 behaviour, A12, A13, global lists byte-identical) and 18-31 (A14 picture) are recorded as passed; I found nothing that needs another human check.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | SC1: Generate Tables writes `sym-lib-table` and `fp-lib-table` into the picked project's folder; KiCad's global tables are unchanged | VERIFIED | `_on_generate` runs `kicad_project.check_write` inside `_busy_cursor()` (main_window.py 3412-3413), then `write_project_tables` (3437); the writer refuses a settings folder (`table.global_folder`, table_generator.py 373). Owner look 18-29 steps 1 and 7: the real global lists byte-identical before and after (hashes and `cmp`). |
| 2 | SC2: the project box shows which project it is, warns when the folder has no `.kicad_pro`, keeps recent projects | VERIFIED (regression check) | Line A / line B in `_build_ui` (1069-1090), `_MODEL_LINE_TEXT` (207), `box_labels` / `remembered_projects` in kicad_project.py unchanged since the last report; quick suite green. |
| 3 | SC3: a library that left the collection drops out of the project's tables at the next Generate and the log names it | VERIFIED (carried) | Unchanged code; tests/test_write_tables.py and tests/test_table_merge.py pass in the quick run. |
| 4 | SC4: Generate states the table model, the User Guide explains it, the app warns when KiCad's global tables also list a managed library | VERIFIED (carried) | Line B, the User Guide section, `shadow_issue` (main_window.py 2512, 3461); unchanged; suite green. |
| 5-12 | The eight earlier gap truths (CR-01 ticks of the written project; pending tick read consumed; no GUI-thread disk access in the box handlers; Generate disabled for an unusable folder; two group boxes with the source sentence; one overridable dialog route; Install Part checks the project only when a row changes; dead code gone) | VERIFIED (carried, regression check) | Code paths still present; `notify.show_outcome` still has its one caller `_notify` (main_window.py 3378; the only other match is a comment at 2981); quick suite green. |
| 13 | A7 placement as 18-20 built it | SUPERSEDED by A11/A14, not counted | Verified that the 18-20 machinery is gone: no `set_import_action`, `import_button`, `_place_import_button`, `_import_row_btn`, `_import_fallback`, `_IMPORT_COLUMN` or `_empty_import_button` anywhere in kicad_lib_manager/. |
| 14 | A8: no usable project locks both trees' ticks, disables Select All / Deselect All with the A10 tooltip; typed text keeps them editable; scroll, expand, select and the right-click menu keep working | VERIFIED | `set_ticks_locked` / `_apply_tick_lock` / `_lock_row` (library_table.py 181-238); `test_tick_lock_keeps_the_addon_group_and_the_menu` passes; owner look 18-29 step 3. |
| 15 | A13 (supersedes A9a): on Windows the KiCad-open check reads the program names with the Toolhelp snapshot first (ctypes only, no subprocess, no per-process query); tasklist with its retry is only the fallback; an empty or failed listing is None, never "KiCad closed"; Generate right after KiCad starts says "Close this project in KiCad first" | VERIFIED | `_snapshot_process_names` (kicad_process.py 48-86): private `ctypes.WinDLL("kernel32", use_last_error=True)`, explicit argtypes/restype, `c_void_p` handle, `INVALID_HANDLE_VALUE` and NULL checked, `dwSize = sizeof` (568 measured on this 64-bit Python), `szExeFile` WCHAR[260], `CloseHandle` in `finally`, no names -> None. `kicad_running_strict` (116-137) asks it only on win32, then falls back to `_read_process_names` twice. Run here: 748 names in 24.5 ms, and `kicad_running_strict()` returned `[]` with `run_process` patched to raise, so no subprocess started. Strict callers all bind it (kicad_project.py 77, pcm_ops.py six defaults, catalog_dialog.py 451). Tests: `test_snapshot_names_are_read_first_and_no_process_is_started`, `test_failed_snapshot_falls_back_to_tasklist_with_its_retry`, `test_strict_check_gives_none_when_snapshot_and_tasklist_fail`, `test_other_systems_never_take_a_snapshot`, `test_snapshot_reader_lists_this_interpreter` (real, win32) pass. Owner look 18-29 step 5: the open-project sentence, never could-not-check, table files' modification times unchanged. |
| 16 | A9b: a licence page that opens with a refusal shows one dialog titled after the job | VERIFIED (regression check) | `_notify_plan_refusals` (catalog_dialog.py, now reads `plan.refusals` at 2403); suite green. |
| 17 | A9c: the start log line names the folder source with the A1 sentence | VERIFIED (regression check) | `_SOURCE_SENTENCES` unchanged; `Source` members are identities only (collection.py 95-103). |
| 18-21 | Round-2 review WR-01 (drop deferred), WR-02 (path-variable boxes over the origin window), WR-03 (unasked step stays in the log), WR-04 (failed discard shows one dialog) | VERIFIED (regression check) | WR-02/03 code still in `_on_path_var_check` (main_window.py 3110-3138), now through `_live_origin()`; suite green. |
| 22-25 | Round-2 review IN-01 to IN-04 (guide sentence, `_ticks_for` reset, distinct labels, box `deleteLater`) | VERIFIED (regression check) | Unchanged code; suite green. |
| 26 | A11: one slim row, no box and no title, between the KiCad project box and the trees, always shown (also above the empty page); green filled `+ Import Part into Custom...` (contrast at least 4.5:1, normal disabled look) mirroring `_import_part_action`; the Symbols heading holds only Select All and Deselect All; no Import Part button on the Custom row, the heading or the empty page; tooltips, shortcuts, enabled states and busy reasons unchanged; File > Import Part... and drag and drop stay; the collection box has no button row; minimum width does not grow | VERIFIED | `_action_bar` is a plain `QWidget` with a `QHBoxLayout` added after `_project_box` and before the list stack (main_window.py 1092-1119). `ACCENT_BUTTON_QSS` (theme.py 35-40): #107C10 with white bold text (contrast computed 5.4:1), disabled colours of `PRIMARY_BUTTON_QSS`. The button holds no state: `_import_part_action.changed` -> `_sync_import_bar_button` (1106, 1388-1393) copies enabled, tooltip and status tip; `_refresh_busy_controls` gates `_act_import` and `_import_part_action` from one `catalog_gated` list (1756-1775). Empty page has no button and its text points at the bar (242); `_apply_focus` focuses the bar button with no part (1380-1386). Tests pass: `test_action_bar_between_the_project_box_and_the_trees`, `test_import_bar_button_follows_the_action`, `test_import_bar_button_is_green_with_readable_text`, `test_action_bar_shows_above_the_empty_page`, `test_the_trees_carry_no_import_button`, `test_action_bar_never_widens_the_window`, `test_layout_fits_at_900_by_600`. Owner look 18-29 step 2. |
| 27 | A12: while locked the check boxes of both trees are drawn greyed; names, sources and status keep their colours; menu, selection, scrolling and expand/collapse keep working; unlocking restores the normal look | VERIFIED | `_LockedTickDelegate` (library_table.py 43-91) set on column 0 of both trees (166-169): `greyed()` reads `ticks_locked()` at paint time, skips rows with no check state and the add-on group; `paint` draws the cell normally clipped outside the indicator rect, then the indicator only from an option with `State_Enabled` cleared and the Disabled colour group. No flag, check state or tooltip is changed for the drawing; `_apply_tick_lock` repaints both viewports (220). `test_locked_ticks_are_drawn_greyed` compares pixels in Fusion (and windows11 / windowsvista when they draw): indicators differ, everything outside them is identical, unlocking restores the image; `test_greyed_ticks_follow_the_lock` checks the rule and that flags, states and fonts are unchanged. Owner look 18-29 steps 3 and 4. |
| 28 | A14: `Rescan` follows the green button directly, on the left, at the same height, normal look; nothing at the right end; layout only; minimum size does not grow; Rescan stays out of both boxes | VERIFIED | `action_bar_layout` adds `_import_bar_button`, `_rescan_btn`, then `addStretch(1)` (main_window.py 1114-1118); `_rescan_btn.setMinimumHeight(_import_bar_button.sizeHint().height())` (1112), no style sheet on Rescan. `test_rescan_follows_the_import_button` checks the order, a gap of 0-12 px, equal top and height, empty right third, Rescan's empty style sheet, tooltips and shortcuts; `test_top_of_window_layout`, `test_action_bar_never_widens_the_window` pass. CLAUDE.md Action bar bullet and help_dialog.py 134 and 318 say "right after"; no sentence says "on the right". 18-31 picture geometry: Rescan 6 px after the green button, both 36 px tall, 804 px free on the right; owner answered pass. |
| 29 | Third review WR-01 and IN-01 to IN-04: a deleted origin window is treated like none and the path-variable step always ends; `plan.refusals` read directly; `Source` uses `auto()`; the `kicad_process` docstring is accurate; the dead icon-text call is gone and the two Import Part actions share one gating list | VERIFIED | `_live_origin()` (main_window.py 3081-3090) uses `shiboken6.isValid`; `_confirm_path_var_changes` (2993) and `_notify_issues(..., origin=self._live_origin())` (3135) use it; `_dialog_parent` (3357-3370) skips a deleted origin; `_on_path_var_check` ends the step and re-raises in `except BaseException` (3150-3158). Tests pass: `test_deleted_origin_sends_the_question_to_the_main_window`, `test_deleted_origin_builds_the_kicad_open_box_on_the_main_window`, `test_path_variable_step_ends_when_its_question_raises`. IN-01: catalog_dialog.py 2403. IN-02: collection.py 100-103. IN-03: kicad_process.py docstring 1-8. IN-04: no `setIconText` in main_window.py; the comment at 1095-1097 explains the two actions. 18-REVIEW-DISPOSITION.md: open 0. |

**Score:** 29/29 truths verified (4 ROADMAP criteria, 8 earlier gap truths, 11 round-2 truths, A11, A12, A13, A14, the third review's fixes); truth 13 superseded and not counted; 0 present-but-behavior-unverified.

### Prohibitions (must-NOT, plans 18-26 to 18-31)

| Plan | Prohibition | Tier | Disposition | Evidence |
|------|-------------|------|-------------|----------|
| 18-26 | No subprocess when the snapshot succeeds | test | enforced | `test_snapshot_names_are_read_first_and_no_process_is_started`; my run with `run_process` patched to raise |
| 18-26 | A failed listing never counts as closed | test | enforced | `test_strict_check_gives_none_when_snapshot_and_tasklist_fail`, the parametrised unknown-listing tests |
| 18-26 | No third-party dependency | test | enforced | only `ctypes` imported; requirements files unchanged since f380800 |
| 18-27 / 18-30 | No second source of truth for Import Part's state | test | enforced | `test_import_bar_button_follows_the_action`; the button has no `setEnabled` caller other than `_sync_import_bar_button` |
| 18-27 / 18-30 | Minimum size does not grow | test | enforced | `test_action_bar_never_widens_the_window`, `test_layout_fits_at_900_by_600` (18-30 recorded 686 x 451 before and after) |
| 18-27 | No Import Part button on the Custom row, heading or empty page; no button row in the collection box | test | enforced | `test_action_bar_between_the_project_box_and_the_trees`, `test_the_trees_carry_no_import_button`, `test_action_bar_shows_above_the_empty_page` |
| 18-28 | Names and status not greyed; drawing is paint-only; menu, selection, scroll, expand keep working | test | enforced | `test_locked_ticks_are_drawn_greyed`, `test_greyed_ticks_follow_the_lock`, `test_tick_lock_keeps_the_addon_group_and_the_menu` |
| 18-30 | No widget at the right end; tooltips, shortcuts, states unchanged; `_path_var_busy` never left True; no real modal box in tests | test | enforced | `test_rescan_follows_the_import_button`, the three WR-01 tests, the autouse `dialogs` recorder (quick suite green) |
| 18-29 | KiCad's real global lists not written during the owner look | judgment | resolved by evidence | 18-29-SUMMARY steps 1 and 7: hashes and `cmp` equal |
| 18-29 / 18-31 | No workstation path, user name, computer name or e-mail in the SUMMARYs | judgment | resolved by evidence | grep of 18-26..18-31 SUMMARYs for user, drive and AppData paths: no match |
| 18-31 | Picture and script not in the repository; window not shown, no button pressed, KiCad not started; real settings untouched | test / judgment | resolved by evidence | `git ls-files` has no picture or script; 18-31-SUMMARY: `WA_DontShowOnScreen`, `grab()`, scratch root and empty environment; the owner was present for the check |

### Deferred Items

None.

### Advisory (New Scope, Unevidenced)

None.

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `kicad_lib_manager/kicad_process.py` | Toolhelp snapshot first, tasklist / ps fallback with retry | VERIFIED | `_snapshot_process_names`, `_PROCESSENTRY32W`, `_INVALID_HANDLE_VALUE`; real read works here |
| `kicad_lib_manager/widgets/theme.py` | `ACCENT_BUTTON_QSS` | VERIFIED | green fill, white bold text, PRIMARY's disabled colours |
| `kicad_lib_manager/main_window.py` | action bar (A11/A14), `_sync_import_bar_button`, `_live_origin`, WR-01 cleanup | VERIFIED | 1092-1119, 1388-1393, 3081-3090, 3150-3158 |
| `kicad_lib_manager/widgets/library_table.py` | `_LockedTickDelegate`, no Import Part machinery | VERIFIED | 43-91, 166-169; the 18-20 machinery removed |
| `kicad_lib_manager/widgets/catalog_dialog.py` | `refusals = plan.refusals` | VERIFIED | 2403 |
| `kicad_lib_manager/collection.py` | `Source` with `auto()` | VERIFIED | 100-103 |
| `tests/test_kicad_process.py` | snapshot stubbed autouse, snapshot-first / fallback / fail-closed tests, win32 smoke | VERIFIED | autouse fixture at 18-21; tests 240-296 |
| `tests/test_library_table_widget.py` | pixel test of greyed indicators | VERIFIED | `test_locked_ticks_are_drawn_greyed` 1170 |
| `tests/test_main_window_import.py` | `test_rescan_follows_the_import_button` | VERIFIED | 1286 |
| `tests/test_main_window.py` | deleted-origin and raising-question tests | VERIFIED | 2552, 2583, 2608 |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `kicad_project.process_check` | `kicad_process.kicad_running_strict` | default argument | WIRED | kicad_project.py 77 |
| `kicad_running_strict` | `run_process` (tasklist / ps) | `_read_process_names(platform)` only after a None snapshot or off Windows | WIRED | kicad_process.py 126-130 |
| `_import_part_action.changed` | `_import_bar_button` | `_sync_import_bar_button` | WIRED | main_window.py 1106 |
| `_refresh_busy_controls` | `_act_import`, `_import_part_action` | one `catalog_gated` tuple | WIRED | main_window.py 1756-1775 |
| `_import_bar_button` | theme | `setStyleSheet(ACCENT_BUTTON_QSS)` | WIRED | main_window.py 1103 |
| `action_bar_layout` | `_rescan_btn` | `addWidget` after the green button, then the stretch | WIRED | main_window.py 1116-1118 |
| `_LockedTickDelegate.greyed` | `LibraryTableWidget.ticks_locked()` | read at paint time; set from `MainWindow._refresh_tick_lock` | WIRED | library_table.py 54-61 |
| both trees | delegate | `setItemDelegateForColumn(0, ...)` | WIRED | library_table.py 168-169 |
| path-variable step | question / KiCad-open box / outcome dialog | `_live_origin()` | WIRED | main_window.py 2993, 3135 |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| KiCad-open result | `names` | Toolhelp snapshot (748 names read here), else tasklist / ps | yes | FLOWING |
| greyed tick drawing | `ticks_locked()` | `_project_box_reason` -> `_refresh_tick_lock` -> `set_ticks_locked` | yes | FLOWING |
| bar button state | enabled, tooltip, status tip | `_import_part_action`, driven by `_refresh_busy_controls` | yes | FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Toolhelp reader reads real names, no subprocess | `env/Scripts/python.exe -c` calling `_snapshot_process_names()` and `kicad_running_strict()` with `run_process` patched to raise | 748 names in 24.5 ms; `[]` returned; `sizeof(_PROCESSENTRY32W)` 568 | PASS |
| A13 / A12 / A14 / WR-01 named tests | `pytest -n 0 tests/test_kicad_process.py` plus the named tests of truths 26-29 | 38 passed, then 7 passed | PASS |
| Quick suite | `env/Scripts/python.exe -m pytest -q --tb=short -p no:cacheprovider` | 6241 passed, 4 skipped (3 symlink privilege, 1 real-config opt-in), 140.8 s | PASS |
| Full suite, skip budget, pre-publish scan | 18-31 gate | 6524 passed, 5 skipped, budget OK, scan clean | PASS (carried; no code changed after 18-31) |
| Debt markers in lines added since f380800 | `git diff f380800 HEAD -- kicad_lib_manager` grep for TBD / FIXME / XXX / TODO / HACK / PLACEHOLDER | no match | PASS |

### Probe Execution

No probes declared for this phase. Step 7c skipped.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| TBL-03 | 18-01, 02, 06, 07, 09, 11, 14, 16..19 and the gap plans | project-local tables, never global | SATISFIED | truths 1, 5-12, 15 |
| TBL-04 | 18-04, 05, 07, 09..12, 19..21, 27, 28, 30 | project box shows the project, warns, keeps recents | SATISFIED | truths 2, 14, 26-28 |
| TBL-05 | 18-03, 14, 19 | removed library drops out and is logged | SATISFIED | truth 3 |
| TBL-06 | 18-01, 03, 05, 12..19 | table model stated at Generate and in the User Guide | SATISFIED | truth 4 |
| TBL-07 | 18-03, 06, 14, 18, 19 | warn when global tables also list a managed library | SATISFIED | truth 4 |

REQUIREMENTS.md marks TBL-03..TBL-07 `[x]` / Complete; with the gaps closed that now agrees with the code. No orphaned requirement.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| none | | no debt markers, no stubs in the changed code | | |

### Human Verification Required

None. The owner looks of 18-29 (A11 behaviour, A12, A13, global lists unchanged) and 18-31 (the A14 picture) are recorded as passed, and what they looked at is unchanged since.

### Gaps Summary

None. A11 (as amended by A14), A12 and A13 are built and tested, WR-01 and IN-01 to IN-04 of the third review are fixed, the earlier truths still hold, and the quick suite is green. Phase 18 achieves its goal.

---

_Verified: 2026-12-04_
_Verifier: Claude (gsd-verifier)_

## Post-verification change (orchestrator, 2026-12-04)

After this report, commit 40586b6 changed one covered file: the module docstring of `kicad_lib_manager/kicad_process.py` now also names the Pin step among the warn-only users of `kicad_running` (security audit advisory 5). No code line changed. The same commit gave `tests/test_notify.py::test_unexpected_modal_box_fails_the_test` the `qapp` fixture so it passes when run alone (advisory 1). `tests/test_notify.py` and `tests/test_kicad_process.py` pass (45 passed). The digest was refreshed for this docstring-only change; the findings above stand unchanged.
