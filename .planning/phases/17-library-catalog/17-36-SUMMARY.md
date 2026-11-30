---
phase: 17-library-catalog
plan: 36
subsystem: catalog
tags: [kicad, plugin-content-manager, update, remove, update-check, catalog-window, main-window]

requires:
  - phase: 17-library-catalog
    provides: "17-33 pcm_ops plan/stage/apply for update and remove; 17-34 the KiCad-way window flow (CatalogServices KiCad fields, _begin_kicad_flow, CatalogOutcome.where); 17-35 the Details buttons per KiCad-way state; 17-31 the KiCad add-ons group (_start_addon_read)"
provides:
  - "Update This Library on a KiCad-way row: look (plan + download and check), UpdatePreviewPage.show_package_plan, Update Library (a write that cannot be stopped halfway)"
  - "Remove This Library on a KiCad-way row: RemovePage.show_package_plan, Remove Library through pcm_apply_remove"
  - "main window: the where='kicad' follow-up with the finishing state, _start_addon_check (the startup check of KiCad's list), the menu count of git and KiCad-list updates"
  - "kicad_pcm.addon_updates_line"
affects: [17-37, 17-38]

actuals:
  tokens: 20235
  tasks: 3
  commits: 7
plan_head_before: 17c722b2467e377f0fcb31b591d94c384a2bbb66
plan_head_after: ec11141074252a7bd4110ce0695ba2d4950b504f
commits: 7

tech-stack:
  added: []
  patterns:
    - "A job that writes in KiCad's folders and cannot be stopped halfway carries _Job.final: its cancel button is disabled with a tooltip and a close is ignored with a strip line"
    - "MainWindow._start_addon_read(then=...): what waits for the newest add-on read runs once it answers or fails; a read started meanwhile carries it over"
    - "A KiCad-way outcome (where='kicad') sets the catalog window's finishing state and ends it after the add-on group was read again; no collection rescan, no path-variable question, no overlay"

key-files:
  created: []
  modified:
    - kicad_lib_manager/widgets/catalog_dialog.py
    - kicad_lib_manager/widgets/catalog_pages.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/catalog/kicad_pcm.py
    - tests/test_catalog_dialog_kicad.py
    - tests/test_main_window_addons.py
    - tests/test_kicad_pcm.py

key-decisions:
  - "The KiCad way's Update Library is job phase 'apply' with final=True (not stoppable, close ignored with UPDATE_CLOSE_TEXT); the git update's apply stays stoppable"
  - "Look for changes of a KiCad-way update = pcm_plan_update then, without a refusal, pcm_stage_update in the same 'look' job; the bar follows the download, the text stays 'Looking for changes in {name}...'"
  - "Keep Current Version (and a close) with a waiting KiCad-way download deletes it; a close logs 'Stopped updating {name}. It stays on its current version.'; Keep Current Version itself logs nothing, as the git update's"
  - "The startup check of KiCad's list reads nothing from the network when KiCad's record has no library package; its names are KiCad's record names sorted case-insensitively"
  - "The startup line is logged only by the check after a folder's first scan; the recount after a KiCad-way job and after the window's Check for Updates is quiet"
  - "Check for Updates in the window keeps its Git gate (disabled without Git); it now also reads KiCad's list and view again"

patterns-established:
  - "UpdatePreviewPage.show_notice replaces its previous notice (notice_text() reads it), like PackagePreviewPage"

requirements-completed: [CAT-04, CAT-07, CAT-10, CAT-09]

coverage:
  - id: D1
    description: "Tracer: an Update available row of KiCad's list goes Looking for changes -> preview (1.0 -> 1.1, PCM_New added, PCM_Old removed in amber with the note, keep KiCad closed) -> Update Library -> ✓ Installed at 1.1, result strip with the number-form count, no Generate Tables, outcome (update, kicad)"
    requirement: CAT-04
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_tracer_update_the_kicad_way"
        status: pass
    human_judgment: false
  - id: D2
    description: "A KiCad-way outcome makes the main window re-read the add-on group with the catalog's finishing state set and cleared; no question, no collection rescan, no overlay; a failed one does nothing"
    requirement: CAT-10
    verification:
      - kind: automated_ui
        ref: "tests/test_main_window_addons.py#test_kicad_way_job_re_reads_the_group"
        status: pass
    human_judgment: false
  - id: D3
    description: "Remove the KiCad way: Remove {name}? with the folders, size, Libraries that leave KiCad (Kind column, number-form count), lib_auto_remove line; Keep Library default, Esc, first focus; Ctrl+Return never removes; Removing {name}... not stoppable, close ignored; row Not installed, outcome (remove, kicad)"
    requirement: CAT-04
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_remove_the_kicad_way"
        status: pass
    human_judgment: false
  - id: D4
    description: "A failed Remove keeps KiCad's record and the row and shows the reason with Back to List"
    requirement: CAT-04
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_remove_failure_keeps_the_record"
        status: pass
    human_judgment: false
  - id: D5
    description: "Update refusals in the window: pinned (forced call), another repository, keep files on update, KiCad open or unknown at plan, KiCad started during the preview (download waits, button stays), KiCad unknown at Remove Library"
    requirement: CAT-04
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_update_refusals_in_the_window"
        status: pass
    human_judgment: false
  - id: D6
    description: "Close rules of the KiCad-way update: Cancel Updating and Stop and Close delete the download and log the stop; Keep Current Version deletes it; closing during Update Library is ignored; a close with a waiting download deletes it"
    requirement: CAT-04
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_update_close_rules"
        status: pass
    human_judgment: false
  - id: D7
    description: "Startup check of KiCad's list: one info line and the menu count; git and KiCad-list updates counted together; pinned adds nothing; no list and no copy is silent; no file in the collection or KiCad's folders changes; quiet recount after a KiCad-way job"
    requirement: CAT-07
    verification:
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_addon_updates_line"
        status: pass
      - kind: automated_ui
        ref: "tests/test_main_window_addons.py#test_startup_check_of_kicads_list"
        status: pass
      - kind: automated_ui
        ref: "tests/test_main_window_addons.py#test_kicad_way_update_recounts_the_menu"
        status: pass
    human_judgment: false
  - id: D8
    description: "Check for Updates in the catalog window reads KiCad's list again and the rows of KiCad's list follow"
    requirement: CAT-09
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_check_for_updates_reads_the_list_again"
        status: pass
    human_judgment: false
  - id: D9
    description: "The live flows against a real KiCad add-on folder and KiCad's real list (KiCad picking up the new version, the rows it drops after Remove) and how the pages read"
    verification: []
    human_judgment: true
    rationale: "KiCad's own behaviour after restart and the wording on screen are owner checks (plan 17-38); the tests use tmp KiCad folders and fake fetches"

duration: 20min
completed: 2026-11-30
status: complete
---

# Phase 17 Plan 36: Update and Remove the KiCad way, the main window follow-up and the startup check of KiCad's list Summary

**A library installed the KiCad way can now be updated and removed from the catalog window: Update This Library looks for changes (plan with the strict KiCad check, then the new version downloaded and checked into the staging folder), shows the version change and the libraries added and removed, and Update Library replaces the package's folders and KiCad's record as one write that cannot be stopped halfway; Remove This Library names the folders, their size and the libraries that leave KiCad behind a safe-by-default confirmation. After either job the main window re-reads its KiCad add-ons group with no rescan and no question, and at every start a background check of KiCad's list logs one line and counts its updates with the catalog's git updates in the menu.**

## Performance

- **Duration:** about 20 min
- **Started:** 2026-11-30T16:52:17Z
- **Completed:** 2026-11-30T17:12:19Z
- **Tasks:** 3 (1 tracer, 2 auto; all TDD)
- **Files modified:** 7

## Accomplishments

- Tracer (Task 1): Update This Library on a KiCad-way row, through the preview, to the new version; the main window's `where="kicad"` follow-up.
- Task 2: Remove the KiCad way, its failure path, and the update refusals and close rules in the window.
- Task 3: `kicad_pcm.addon_updates_line`, the startup check of KiCad's list, the joint menu count, Check for Updates reading the list again.
- WINDOWS.md entry 3 (the Update and Remove clicks of KiCad-way rows returned early) is closed: both buttons run their flows.

## The texts and surface as coded (for 17-37 docs and the 17-38 owner check)

**Update (catalog window)**

| Where | Text |
|-------|------|
| job strip during the look | `Looking for changes in {name}...` with `Cancel Updating` (enabled; the bar follows the download) |
| preview heading / buttons | `Update {name}`; `Keep Current Version` (tooltip `Do not update. Nothing changes.`) and `Update Library` |
| preview rows | `Version` `{installed}  ->  {new}` in Mono (`(testing version)` added for a testing version); `Libraries added` / `Libraries removed` with KiCad's names (removed in amber with `⚠ ` and `Projects that use a removed library lose those parts.`), `None` under `(0)` when empty, collapsed above 3; staged warnings; amber `Keep KiCad closed until this ends: KiCad keeps its own list of installed add-ons.`; no Files changed row |
| refusals (Back to List only) | pcm_ops texts: `PINNED_TEXT`, `{name} was installed from {repository}. Update it with KiCad's Plugin and Content Manager.`, `KEEPS_FILES_TEXT`, `KICAD_RUNNING_TEXT`, `KICAD_UNKNOWN_TEXT`, `CURRENT_TEXT`, space, a failed download |
| job strip during Update Library | `Updating {name}...`, `Cancel Updating` disabled, tooltip `Updating cannot be stopped halfway. It ends in a moment.`; a close shows `Updating cannot be stopped halfway. Close this window after it ends.` |
| refused at Update Library | the reason as a `✖` notice on the preview (replacing the previous one); the download waits; log `Could not update {name}: {reason}` |
| success | result strip and log `✓ Updated {name} to {version}: {n library/libraries} added, {n} removed. KiCad sees the new version the next time it starts.` (pcm_ops `UPDATED_TEXT`); no Generate Tables, no catalog.json note |
| stopped | `Stopped updating {name}. It stays on its current version.` (Cancel Updating, Stop and Close, a close with the download waiting); Keep Current Version deletes the download and logs nothing |

**Remove (catalog window)**

| Where | Text |
|-------|------|
| heading / buttons | `Remove {name}?`; `Keep Library` (default, Esc, first focus) and `Remove Library` (destructive; Ctrl+Return never presses it) |
| lead | `KICAD_REMOVE_LEAD_TEXT` `This deletes the folders of {name} in KiCad's add-on folder ({size}) and its entry in KiCad's list of installed add-ons.` then each folder in Mono; with no folder `KICAD_REMOVE_GONE_TEXT` `The folders of {name} are already gone from KiCad's add-on folder, so only its entry in KiCad's list of installed add-ons is removed.` |
| list | `LEAVE_KICAD_TITLE` heading `Libraries that leave KiCad: {leave_counts(s, f)}` (`1 symbol and 1 footprint library`, `2 symbol and 3 footprint libraries`, `1 symbol library`), columns Library and Kind |
| KiCad's rows | `KICAD_LEAVE_AUTO_TEXT` `KiCad drops them from its library lists the next time it starts.` or `KICAD_LEAVE_MANUAL_TEXT` `Your KiCad setting keeps their rows in KiCad's library lists; remove them there yourself.`; then the keep-KiCad-closed line |
| job strip | `Removing {name}...` (indeterminate), `Cancel Removing` disabled with `Removing cannot be stopped halfway. It ends in a moment.`; a close shows `Removing cannot be stopped halfway. Close this window after it ends.` |
| failure | the `✖` reason (for example `REMOVE_FAILED_TEXT`, ending `KiCad's record of it was kept.`) with Back to List; record and row unchanged; log `Could not remove {name}: ...` (a text that starts so is kept as is) |
| success | `✓ Removed {name} from KiCad's add-on folder. ` + pcm_ops `AUTO_REMOVE_TEXT` / `NO_AUTO_REMOVE_TEXT`; the row reads `Not installed` |

**Code surface**

- `CatalogServices`: `pcm_plan_update`, `pcm_stage_update`, `pcm_apply_update`, `pcm_plan_remove`, `pcm_apply_remove`.
- `catalog_dialog`: `_begin_kicad_flow("update" | "remove", row)` -> `_begin_kicad_update` (job `look`) / `_begin_kicad_remove` (job `plan`); `_on_kicad_looked`, `_apply_kicad_update` (job `apply`, `final=True`), `_on_kicad_applied`, `_on_update_back`, `_on_update_discarded`, `_on_kicad_remove_planned`, `_apply_kicad_remove` (job `remove`), `_on_kicad_removed`; `_finish_change(..., generate=)`; `_package_reporter(progress)` shared by the Add and Update downloads; `_Job.final`; `UPDATE_CANCEL_TIP`, `UPDATE_CLOSE_TEXT`. `_on_update_clicked` sends an Update available KiCad-way row, `_on_remove_clicked` an Installed, Update available or folder-missing KiCad-way row, before any Git or catalog.json gate.
- `catalog_pages`: `UpdatePreviewPage.show_package_plan(plan, staged, *, name)` (names from `pcm_ops.update_changes`), `UpdatePreviewPage.notice_text()`, `RemovePage.show_package_plan(plan, *, name)`; constants above.
- `main_window`: `_begin_catalog_followup` for `where == "kicad"` and ok: `set_finishing(True)`, `_start_addon_read(then=self._end_catalog_finishing)`, `_start_addon_check(log=False)`; returns True. `_start_addon_read(then=None)` and `_run_addon_then`. `_start_addon_check(*, log=True)`, `_stop_addon_check`, `_on_addon_check_done(seq, names, *, log)`, `_on_addon_check_failed` (a bug logs `Library catalog step failed: ...` as a warning), attributes `_addon_check`, `_addon_check_seq`, `_addon_update_names`. Started by `_check_catalog_when_due` beside the git check; re-run quietly after a KiCad-way job and after the window's Check for Updates (`_on_catalog_manual_check`); stopped at close. `_refresh_catalog_action` adds `len(_addon_update_names)` to the git count.
- `kicad_pcm.addon_updates_line(names)`: `1 library from KiCad's add-on list has an update: {name}` / `{n} libraries from KiCad's add-on list have updates: {first 4}[ and {m} more]`.

## Task Commits

1. **Task 1 (tracer): Update the KiCad way, the main window follow-up** - `52532b6` (test, RED), `44dbc1a` (feat, GREEN)
2. **Task 2: Remove the KiCad way, refusals and close rules** - `d7be26d` (test, RED), `c245ba6` (feat, GREEN), `e683bcc` (refactor: the update preview's names through `pcm_ops.update_changes`)
3. **Task 3: the startup check of KiCad's list** - `7c5032f` (test, RED), `ec11141` (feat, GREEN)

**Plan metadata:** the docs commit that holds this file and WINDOWS.md, then the STATE and ROADMAP commit.

## Files Created/Modified

- `kicad_lib_manager/widgets/catalog_dialog.py` - services, the KiCad-way update and remove flows, `_Job.final`, Check for Updates re-reads KiCad's list
- `kicad_lib_manager/widgets/catalog_pages.py` - `UpdatePreviewPage.show_package_plan`, `notice_text`, `RemovePage.show_package_plan`, the remove texts
- `kicad_lib_manager/main_window.py` - the `where="kicad"` follow-up, `_start_addon_check`, the menu count (CRLF kept)
- `kicad_lib_manager/catalog/kicad_pcm.py` - `addon_updates_line`
- `tests/test_catalog_dialog_kicad.py` - tracer, remove, failure, refusals, close rules, Check for Updates (`World` takes package keywords)
- `tests/test_main_window_addons.py` - the follow-up, the startup check, the quiet recount
- `tests/test_kicad_pcm.py` - `test_addon_updates_line`

## TDD Gate Compliance

Every task has a `test(17-36)` commit followed by a `feat(17-36)` commit (Task 2 also a `refactor(17-36)`). RED evidence (run with `-n 0`):

- Task 1: the tracer timed out waiting for the download to start (Update This Library did nothing on a KiCad-way row); the main-window test failed on `assert dialog.is_finishing()` (no finishing state for a KiCad-way outcome). Both are the planned behaviour, not fixture faults.
- Task 2: `test_remove_the_kicad_way`, `test_remove_failure_keeps_the_record` and `test_update_refusals_in_the_window` timed out at the Remove click (no KiCad-way remove) - the refusals test reaches its remove case last, but its update cases already passed with the tracer's flow; `test_update_close_rules` passed at RED because Task 1 built the update's cancel and close rules (the plan's Task 2 says "finish the update flow's refusals ... the way 17-34 did for Add", which the tracer already did).
- Task 3: `test_addon_updates_line` failed with `AttributeError` on the missing function; the two main-window tests timed out waiting for the log line and the menu count; the Check for Updates test timed out waiting for `⚠ Update available` (the list was not read again).

## Decisions Made

See `key-decisions` above.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical] Update Library of the KiCad way cannot be stopped halfway**
- **Found during:** Task 1
- **Issue:** the git update's `apply` phase is stoppable (Cancel Updating, the close question); the KiCad way's apply moves folders and writes KiCad's record, so stopping it halfway is not possible (must-have: "the final write cannot be stopped").
- **Fix:** `_Job.final`; `_start_job(..., final=True)` disables the cancel button with `UPDATE_CANCEL_TIP`, and `done()` ignores a close with `UPDATE_CLOSE_TEXT`, as for Add Library and Remove.
- **Committed in:** 44dbc1a

**2. [Rule 2 - Missing critical] A waiting KiCad-way download is deleted on Keep Current Version**
- **Found during:** Task 1
- **Issue:** the update page's back button only left the page; a staged new version would stay in KiCad's staging folder until the next cleanup.
- **Fix:** `_on_update_back` discards it on a worker first; a close with it waiting logs the update's stop line instead of `Nothing was added`.
- **Committed in:** 44dbc1a

**3. [Rule 1 - Bug] UpdatePreviewPage.show_notice stacked notices**
- **Found during:** Task 2 (KiCad started during the preview, then Update Library pressed again)
- **Fix:** the notice replaces the previous one, and `notice_text()` reads it, like `PackagePreviewPage`.
- **Committed in:** 44dbc1a

**4. [Rule 2 - Missing critical] The menu count follows a KiCad-way job and the window's Check for Updates**
- **Found during:** Task 3
- **Issue:** the plan runs the check again after a KiCad-way job; the window's Check for Updates re-reads KiCad's list too, and without a recount the menu kept a count the window no longer showed.
- **Fix:** both run `_start_addon_check(log=False)` (no second log line); covered by `test_kicad_way_update_recounts_the_menu`.
- **Committed in:** ec11141

### Notes

- **The "another repository" refusal in the window** is reached the realistic way: a row of KiCad's list whose record is official when the list is read, then KiCad's record changes to another repository before Update This Library; the plan reads the record again and refuses. A row whose record is of another repository from the start is `Installed in KiCad`, has no buttons and no listing, so the window never starts a flow for it.
- **Check for Updates keeps its Git gate:** without Git the button stays disabled (existing behaviour and tests); the startup check of KiCad's list needs no Git.
- **No network at start without a KiCad library installed:** `_start_addon_check` reads KiCad's list only when KiCad's record holds a library package.
- **Requirements:** CAT-04, CAT-07, CAT-09 and CAT-10 are not flipped to complete in REQUIREMENTS.md (later plans still declare them).
- **The quick parallel run** (Task 3 acceptance) is left to the orchestrator's post-wave gate, as instructed. The three automated commands of the plan pass (95, 107 and 144 tests), and wider runs passed: 598 tests over test_catalog_dialog, _add, _geometry, _update, test_catalog_validate, _layering, test_custom_literals, test_main_window_catalog_jobs, test_catalog_status, test_pcm_ops, test_catalog_pages; 272 tests over test_main_window, _chooser, _import, _migration, _root.

**Total deviations:** 4 auto-fixed (3 Rule 2, 1 Rule 1). **Impact:** safety and consistency of the KiCad-way update and the menu count; no scope creep.

## Issues Encountered

A bash heredoc holding the long Task 2 test block failed to parse in this shell (nothing was appended); the block was written to the scratchpad with the Write tool and appended from there.

## Known Stubs

None. WINDOWS.md entry 3 is marked fixed.

## Threat Flags

None. The surface is the plan's threat model: refusals on the update page and in pcm_ops for pinned or foreign packages (T-17-106), Keep Library as default, Esc and first focus with Ctrl+Return never removing (T-17-107), the startup check on a daemon thread with a sequence counter and silent with no list and no copy (T-17-108), and it only reads besides the existing kept copy of KiCad's list (T-17-109, tested by a file snapshot).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

17-37 can document the texts above (the Update and Remove pages of a library of KiCad's list, the startup line `{n} libraries from KiCad's add-on list have updates: ...`, the joint menu count, Check for Updates reading KiCad's list) in the User Guide and CLAUDE.md. 17-38 (owner check) should look at: an update of a real library of KiCad's list with KiCad closed, KiCad picking up the new version after a restart, a Remove with `lib_auto_remove` on and off, and the startup line with a kept copy offline.

## Self-Check: PASSED

- All 7 modified files exist; commits `52532b6`, `44dbc1a`, `d7be26d`, `c245ba6`, `e683bcc`, `7c5032f`, `ec11141` are ancestors of HEAD on `main`
- Acceptance greps: `def test_tracer_update_the_kicad_way` (1), `pcm_apply_update` in catalog_dialog.py (3), `def test_kicad_way_job_re_reads_the_group` (1), `LEAVE_KICAD_TITLE` in catalog_pages.py (2), `def test_remove_the_kicad_way` (1), `def addon_updates_line` (1), `def _start_addon_check` (1), `def test_startup_check_of_kicads_list` (1)
- The three automated commands of the plan pass; the quick parallel run is left to the orchestrator

---
*Phase: 17-library-catalog*
*Completed: 2026-11-30*
