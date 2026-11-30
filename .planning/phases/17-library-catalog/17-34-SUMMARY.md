---
phase: 17-library-catalog
plan: 34
subsystem: catalog
tags: [kicad, plugin-content-manager, catalog-window, install, licence-page, package-preview, status-rows]

requires:
  - phase: 17-library-catalog
    provides: "17-28 kicad_process.kicad_running_strict, pcm_ops.closed_check and its texts; 17-31 MainWindow._start_addon_read; 17-32 KicadView, kicad_view, Row.kicad/offer, State.INSTALLED_IN_KICAD/SECOND_COPY, version_label; 17-33 pcm_ops plan_install/stage_install/apply_install/discard, Staged.names (NamesPreview with collisions)"
provides:
  - "CatalogServices: kicad_setup, read_installed, kicad_view, pcm_plan_install, pcm_stage_install, pcm_apply_install, pcm_discard, pcm_fetch, kicad_running_strict"
  - "CatalogOutcome.where ('collection' or 'kicad'), _Flow.kicad and _Flow.row, CatalogDialog._kicad_view read off the GUI thread"
  - "_begin_kicad_flow (add, reinstall) with the jobs plan -> stage -> register and the package page; the D-33 listed git flow removed"
  - "catalog_pages: LicencePage.show_package_plan, PackagePreviewPage (show_package, show_notice, notice_text, clash_list, what_rows), kind_count, version_text and the KiCad-way texts"
  - "status.READING_KICAD_TEXT; every listing row is a KiCad-way row keyed by its identifier"
  - "window texts INSTALLED_IN_KICAD_TEXT, INSTALLED_IN_KICAD_TIP, SECOND_COPY_TEXT, PINNED_TIP, KICAD_UNREAD_TEXT"
affects: [17-35, 17-36, 17-37]

actuals:
  tokens: 22800
  tasks: 3
  commits: 5
plan_head_before: 542e68ae73bc9da50d7f94786cdc9ff0e035def2
plan_head_after: c40d7c5d139d75eb24b591de0b1ee7baa04fe595
commits: 5

tech-stack:
  added: []
  patterns:
    - "A KiCad-way flow in the window: plan job (strict KiCad check, record read again) -> licence page -> stage job (download percent, then Checking) -> package page -> register job (pcm_apply_install, not stoppable) -> view read again -> result strip without Generate Tables"
    - "_action_block(kicad=True) / _external_block(kicad=True): the KiCad way waits only for a job, a finishing change or an outside block, never for Git or catalog.json"
    - "KiCad's view is read off the GUI thread at every load, after KiCad's list was read and after a KiCad-way job; only the newest read answers and an unchanged view (or one with no listings and no records) does not rebuild the list"

key-files:
  created:
    - tests/test_catalog_dialog_kicad.py
  modified:
    - kicad_lib_manager/widgets/catalog_dialog.py
    - kicad_lib_manager/widgets/catalog_pages.py
    - kicad_lib_manager/catalog/status.py
    - kicad_lib_manager/main_window.py
    - tests/test_catalog_dialog.py
    - tests/test_catalog_dialog_add.py
    - tests/test_catalog_status.py
    - tests/test_catalog_dialog_geometry.py

key-decisions:
  - "The plan job of the KiCad way reads KiCad's record again (read_installed) from the view's setup, so the licence page never works from a stale record; the strict check is asked by the plan and again by Add Library (D-43)"
  - "The KiCad way skips the Git and catalog.json checks of _action_block: it needs no Git and writes nothing in the collection (D-38, D-46)"
  - "A KiCad-way outcome (where 'kicad') makes the main window refresh its read-only KiCad add-ons group (_start_addon_read) instead of rescanning a ThirdParty source and offering path variables"
  - "The licence page of the KiCad way shows the share-alike and proprietary notes and the tick only; the not-stated, other and unreadable notes promise a licence file on the preview, which the package preview does not show"
  - "A catalog.json clone of a listed library is a second copy with or without KiCad's view: the listing is never merged into a catalog.json entry again"
  - "A KiCad-way row has no size measured on disk (its folder is KiCad's whole add-on folder): the Size cell shows the size KiCad's record or list gives; its Details hide Libraries and Updates and show KiCad's version"

patterns-established:
  - "kind_count(n, kind) for every KiCad-way count ('1 symbol library', '3 footprint libraries'); plan 17-35 reuses it"
  - "PackagePreviewPage.show_notice replaces its previous notice, so a repeated refusal of Add Library shows one line"

requirements-completed: [CAT-09, CAT-10, CAT-01, CAT-02, CAT-08]

coverage:
  - id: D1
    description: "Tracer: a Not installed library of KiCad's list goes Add This Library -> licence page (version, KiCad's licence, size, KiCad's add-on folder, Download and Check (about 1 MB)) -> checked download -> package preview -> Add Library -> ✓ Installed, one success log line, result strip without Generate Tables, outcome where 'kicad', files and record in the tmp add-on folder, with Git missing"
    requirement: CAT-09
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_tracer_add_the_kicad_way"
        status: pass
    human_judgment: false
  - id: D2
    description: "Counts take the number's form (kind_count): '1 symbol library', '2 symbol libraries'; the preview's check line and folder rows use it"
    verification:
      - kind: unit
        ref: "tests/test_catalog_dialog_kicad.py#test_counts_take_the_number_form"
        status: pass
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_names_preview_variants"
        status: pass
    human_judgment: false
  - id: D3
    description: "Every listing row is a KiCad-way row keyed by its identifier; addable only by KiCad's offer; 'Reading KiCad's settings...' until the window has read KiCad's settings; a clone of a listed library is a second copy"
    requirement: CAT-01
    verification:
      - kind: unit
        ref: "tests/test_catalog_status.py#test_listing_rows"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_status.py#test_listing_rows_can_be_added_only_by_kicads_offer"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_status.py#test_a_recorded_library_never_takes_a_listing"
        status: pass
      - kind: automated_ui
        ref: "tests/test_catalog_dialog.py#test_rows_of_kicads_list_wait_for_kicads_settings"
        status: pass
    human_judgment: false
  - id: D4
    description: "Status cells: Installed in KiCad (muted, tooltip), ⚠ Problem: second copy (amber), pinned reads Installed with the pin tooltip, an installed KiCad-way row reads ✓ Installed once KiCad's list was read"
    requirement: CAT-01
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog.py#test_kicad_way_status_cells"
        status: pass
    human_judgment: false
  - id: D5
    description: "KiCad open or its state unknown refuses on the licence page (Back to List only, nothing downloaded) and at Add Library (the download waits, Add Library and Discard Download stay, one log line, nothing written); Add Library works again once KiCad is closed"
    requirement: CAT-10
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_kicad_open_refuses_on_the_licence_page"
        status: pass
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_kicad_check_failed_refuses"
        status: pass
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_kicad_started_during_the_preview"
        status: pass
    human_judgment: false
  - id: D6
    description: "A failed download offers Try Again (offline, slow, HTTP); Cancel Adding stops the download and deletes it; the close rules (question during the download, ignored during Add Library, a waiting download deleted on close); Discard Download"
    requirement: CAT-02
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_failed_download_offers_try_again"
        status: pass
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_cancel_adding"
        status: pass
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_close_rules"
        status: pass
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_discard_download"
        status: pass
    human_judgment: false
  - id: D7
    description: "Reinstall This Library on a KiCad-way Problem: folder missing row runs the same pages with Reinstall headings and buttons and ends Installed"
    requirement: CAT-09
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_reinstall_kicad_way"
        status: pass
    human_judgment: false
  - id: D8
    description: "Names in KiCad follow KiCad's settings (auto add off, names taken, testing version labelled on both pages); the clash list of the package preview names KiCad stock and Custom clashes with KICAD_CLASH_NOTE, nothing renamed, Add Library not blocked, the stage job receives the scan's maps and the stock names"
    requirement: CAT-08
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_names_preview_variants"
        status: pass
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_kicad_way_clashes_are_listed"
        status: pass
    human_judgment: false
  - id: D9
    description: "Backstops: at 760 x 520 the licence page and the package preview keep both buttons in view; a name with markup shows as typed"
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_pages_keep_their_buttons_in_view_at_the_window_minimum"
        status: pass
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_a_name_with_markup_shows_as_typed"
        status: pass
    human_judgment: false
  - id: D10
    description: "The package preview's wording and layout read well to the owner on a real KiCad installation (what lands where, the names, the keep-KiCad-closed line)"
    verification: []
    human_judgment: true
    rationale: "Plain-language wording and the look of a new page are a judgment call; the tests pin the texts, not how they read together"

duration: 21min
completed: 2026-11-30
status: complete
---

# Phase 17 Plan 34: Add a library of KiCad's list the KiCad way from the catalog window Summary

**The catalog window now adds a library of KiCad's add-on list where KiCad's own manager sees it: Add This Library plans with the strict KiCad check, the licence page shows KiCad's version, licence, size and add-on folder, Download and Check fetches and checks the package with a percentage and Cancel, a new package preview says what lands in KiCad's add-on folder and record, the names KiCad gives and the clashes, and Add Library is the one place that writes. Every row of KiCad's list follows KiCad's record, and the D-33 clone of a listed library is gone.**

## Performance

- **Duration:** about 21 min
- **Started:** 2026-11-30T16:03:49Z
- **Completed:** 2026-11-30T16:25Z
- **Tasks:** 3 (1 tracer, 2 auto)
- **Files modified:** 9 (1 created)

## Accomplishments

- Tracer (Task 1): the full Add path of a library of KiCad's list, with the real `pcm_ops` functions on a tmp KiCad settings folder and add-on folder, Git missing.
- Task 2: `status.row_statuses` keys every listing by its identifier and reads addable only from KiCad's offer; the window's cells for Installed in KiCad, second copy and pinned.
- Task 3: refusals and edges (KiCad open, KiCad's state unknown, KiCad started during the preview, failed download with Try Again, Cancel, close rules, Discard, Reinstall, names variants, clashes) plus two backstops.

## The surface as coded (for 17-35 to 17-37)

**`widgets/catalog_dialog.py`**

- `CatalogServices` new fields: `kicad_setup = kicad_pcm.locate`, `read_installed = kicad_pcm.read_installed`, `kicad_view = kicad_pcm.kicad_view`, `pcm_plan_install`, `pcm_stage_install`, `pcm_apply_install`, `pcm_discard` (pcm_ops), `pcm_fetch = pcm_download.download_package`, `kicad_running_strict = kicad_process.kicad_running_strict`. `kicad_running` stays the git flows' check.
- `CatalogOutcome.where`: `"collection"` (default) or `"kicad"`; `_emit_outcome` sets `"kicad"` for every KiCad-way flow.
- `_Flow(kind, id, name, plan, url, kicad=False, row=None)`; `listed` is gone.
- `self._kicad_view` (None until read), `_start_view_read()` (setup, record, `kicad_view(setup, installed, self._listings)` on a daemon thread; `_on_view` drops older reads and skips the rebuild when the view is unchanged or has neither listings nor records; `_on_view_failed` logs `Library catalog step failed:` and builds a view whose offers carry `KICAD_UNREAD_TEXT`).
- `_is_kicad_row(row)`: no curated entry, no catalog.json entry, and a listing or a KiCad record.
- `_action_block(kicad=False)` / `_external_block(kicad=False)`: with `kicad=True` only a job, a finishing change and `set_blocked` count.
- Flow: `_on_add_clicked` -> `_begin_kicad_flow("add", row)`; `_on_reinstall_clicked` on a FOLDER_MISSING row with `row.kicad` -> `_begin_kicad_flow("reinstall", row)`. Jobs: `plan` (`pcm_plan_install(setup, package, read_installed(setup), running=kicad_running_strict, free_space=..., reinstall=...)`) -> `_on_kicad_planned` (`LicencePage.show_package_plan`) -> `stage` via `_start_download` -> `_start_kicad_download` (download bytes as whole per cent capped at 99, no value when the size is unknown, `100` for the check step; stock names read inside the job, `_nickname_maps(flow.id)` on the GUI thread; a result that arrives after Cancel is discarded) -> `_on_kicad_staged` (`PackagePreviewPage.show_package`, page kind `"package"`) -> `register` via `_on_package_primary` (`pcm_apply_install(staged, running=kicad_running_strict)`) -> `_on_kicad_registered` (errors: one `Could not add/reinstall {name}: ...` line and `show_notice`, the download waits; success: each Issue logged, view read again, rows refreshed, row selected, result strip with the success text and no Generate Tables or catalog.json note, outcome `where="kicad"`). Discard Download -> `_on_package_back` (`discard` job with `pcm_discard`). `_release_download` discards a `pcm_ops.Staged` with `pcm_discard`.
- Refused or failed downloads reuse `AddPreviewPage.show_refusal` through `_show_refusal`; `RETRY_CODES` gained `catalog.download_offline`, `catalog.download_slow`, `catalog.download_http`.
- `_status_cell(row, *, list_read=False)`: INSTALLED with `row.kicad`: pinned -> `Installed` (MUTED, `PINNED_TIP`), else `✓ Installed` when KiCad's list was read (live or copy), else `Installed` with `INSTALLED_TIP`; `INSTALLED_IN_KICAD` -> `Installed in KiCad` (MUTED, `INSTALLED_IN_KICAD_TIP`); `SECOND_COPY` -> `⚠ Problem: second copy` (AMBER).
- Details of a KiCad-way row: no size measured on disk (`_on_disk` is False when `row.kicad` is set), Libraries and Updates hidden, Installed version from KiCad's record, Reinstall shown for its FOLDER_MISSING state. Update and Remove of KiCad-way rows are not wired yet (17-35).

**`widgets/catalog_pages.py`**

- `kind_count(n, kind)`, `version_text(version, status)` (uses `kicad_pcm.version_label`), `_whole_mb(bytes)`.
- `LicencePage.show_package_plan(plan, *, name, licence_label, licence_class, page_url="", reinstall=False)`: body, Repository and `Read the licence on the repository page` (only with a page), Licence, share-alike/proprietary note and tick, Version, Size (install size), Will be installed in (add-on folder, Mono, with `KICAD_FOLDER_NOTE`), the refusal rows (Back to List only), primary `download_text(download size in MB)`.
- `PackagePreviewPage(ReviewPage)`: `show_package(staged, *, name, reinstall=False, licence_line)`, `show_notice(text)` (replaces the previous one), `notice_text()`, `clash_list()`, `what_rows()`, `is_refusal()` (always False). Sections: the check line (`PACKAGE_DOWNLOADED_TEXT`), What will be added (one row per kind folder `<add-on folder>/<kind>/<folder id>/`, then KiCad's record file with `KICAD_RECORD_TEXT`), Version, Names in KiCad (`NAMES_KICAD_TEXT`, `NAMES_TAKEN_TEXT` with ⚠ when auto add is on, `NAMES_KICAD_OFF_TEXT` with ⚠ when it is off), Libraries with the same name (`NO_CLASH_TEXT` or the list with `KICAD_CLASH_NOTE`), the licence line, the staged warnings, `KICAD_CLOSED_TEXT` (amber).

**`catalog/status.py`**: `READING_KICAD_TEXT = "Reading KiCad's settings..."`; `_listing_id`, `listing_of` and the plan 17-25 merge are gone; second copies are flagged with or without a view; a listing row without an offer (no view, or a view read before the listings) is not addable with `READING_KICAD_TEXT`.

**`main_window.py`**: `_begin_catalog_followup` calls `_start_addon_read()` for an ok outcome with `where == "kicad"` and starts no rescan.

## Task Commits

1. **Task 1 (tracer): Add the KiCad way** - `c68a0d9` (test, RED), `3e7cce4` (feat, GREEN)
2. **Task 2: KiCad-way rows and the new cells** - `f8eeef1` (feat, with its tests)
3. **Task 3: refusals and edges** - `b9f7dbd` (test, RED), `c40d7c5` (feat, GREEN)

**Plan metadata:** the docs commit that holds this file, then the STATE and ROADMAP commit.

## Files Created/Modified

- `kicad_lib_manager/widgets/catalog_dialog.py` - services, KiCad view read, the KiCad-way flow, cells, blocks
- `kicad_lib_manager/widgets/catalog_pages.py` - `show_package_plan`, `PackagePreviewPage`, `kind_count`, texts
- `kicad_lib_manager/catalog/status.py` - listing rows always the KiCad way, `READING_KICAD_TEXT`
- `kicad_lib_manager/main_window.py` - the `where == "kicad"` follow-up
- `tests/test_catalog_dialog_kicad.py` (new, 17 tests); `tests/test_catalog_dialog.py`, `tests/test_catalog_status.py` (listing tests rewritten, new cell and waiting tests); `tests/test_catalog_dialog_add.py` (the three D-33 tests removed); `tests/test_catalog_dialog_geometry.py` (its fake `row_statuses` takes `kicad`)

## Tests removed and added

- Removed (D-38 replaces the D-33 clone): `test_add_from_kicads_list`, `test_refused_check_from_the_list`, `test_add_alternate_from_the_list` (test_catalog_dialog_add.py), with their fixtures (`FOUR_MS_REF`, `ALTERNATE`, `build_listed`).
- Rewritten: `test_listing_rows`, `test_a_recorded_library_never_takes_a_listing` (was `..._takes_its_listing`), `test_listing_folder_without_an_entry_is_a_stray_folder`, `test_without_a_view_the_listing_rows_wait_for_kicad`, `test_without_a_view_a_clone_of_a_listing_is_still_a_second_copy` (test_catalog_status.py); `test_not_addable_rows` (test_catalog_dialog.py).
- Added: `test_listing_rows_can_be_added_only_by_kicads_offer`; `test_rows_of_kicads_list_wait_for_kicads_settings`, `test_kicad_way_status_cells`; the 17 tests of `tests/test_catalog_dialog_kicad.py`.

## Decisions Made

See `key-decisions` above.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical] The main window followed a KiCad-way Add as a collection change**
- **Found during:** Task 1
- **Issue:** `_begin_catalog_followup` would rescan `ThirdParty/<identifier>` (which does not exist), show the refreshing overlay and offer path variables after a KiCad-way Add.
- **Fix:** an ok outcome with `where == "kicad"` refreshes the read-only KiCad add-ons group (`_start_addon_read`) and starts no follow-up. `main_window.py` was not in the plan's files.
- **Files modified:** kicad_lib_manager/main_window.py (CRLF kept)
- **Committed in:** 3e7cce4

**2. [Rule 1 - Bug] A KiCad-way installed row would have measured KiCad's whole add-on folder**
- **Found during:** Task 1
- **Issue:** a row of KiCad's record has KiCad's add-on folder as its folder; `_on_disk` would queue a size measurement of the whole folder.
- **Fix:** `_on_disk` is False for rows with `row.kicad`; the Size cell shows the record's or list's size.
- **Committed in:** 3e7cce4

**3. [Rule 1 - Bug] The KiCad view answer rebuilt the list under a running folder measurement**
- **Found during:** Task 1 (test_installed_size_cell_shows_size_on_disk)
- **Fix:** `_on_view` skips the rebuild when the view is unchanged or there are neither listings nor KiCad records.
- **Committed in:** 3e7cce4

**4. [Rule 3 - Blocking] Test fake signatures**
- `tests/test_catalog_dialog_geometry.py`'s fake `row_statuses` now takes `kicad=None` (the window passes it always). Committed in 3e7cce4.

### Notes

- Task 2 has no separate RED commit: the status change and the rewrite of its tests went in one `feat` commit (the old listing tests contradicted the new contract, so they were rewritten with the code). Task 3's RED commit failed on the missing retry codes only; the rest of its behaviours were already built by the tracer.
- Line endings: two scripted edits briefly wrote CRLF into LF files; they were put back before any commit (the commits show only the real changes).
- **The quick parallel run** (Task 3 acceptance) is left to the orchestrator's post-wave gate, as instructed. The plan's three automated commands pass, and a wider run of 16 catalog modules passed (820 tests: test_catalog_dialog_kicad, _add, _dialog, _pages, _status, _geometry, test_main_window_catalog, _catalog_jobs, test_catalog_dialog_update, test_catalog_layering, test_catalog_validate, test_custom_literals, test_catalog_curated, test_catalog_addons, test_kicad_pcm, test_pcm_ops).

**Total deviations:** 3 auto-fixed (1 Rule 2, 2 Rule 1) and 1 blocking test fix. **Impact:** correctness of the follow-up and of the list; no scope creep.

## Issues Encountered

Bash heredocs holding Python with quotes failed to parse in this shell; the edit scripts were written with the Write tool and run from the scratchpad instead.

## Known Stubs

None. Update and Remove of a KiCad-way row are not offered yet (no buttons for `row.kicad` rows); plan 17-35 wires them.

## Threat Flags

None. The surface is the plan's threat model: `pcm_apply_install` is called only from the package page's primary (T-17-100), the strict KiCad check runs at the plan and at Add Library, Cancel and close discard the staged download (T-17-101), and listing rows never start a clone (T-17-102).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

17-35 can add Update and Remove for `row.kicad` rows with the same pattern (`_is_kicad_row`, `_action_block(kicad=True)`, a plan job with `kicad_running_strict`, `kind_count` for counts, `where="kicad"` outcomes). The User Guide and CLAUDE.md still describe the D-33 Add from KiCad's list; plan 17-37 (or the docs plan) updates them.

## Self-Check: PASSED

- Created and modified files exist; commits `c68a0d9`, `3e7cce4`, `f8eeef1`, `b9f7dbd`, `c40d7c5` are ancestors of HEAD on `main`
- Acceptance greps: `def test_tracer_add_the_kicad_way` (1), `class PackagePreviewPage` (1), `_begin_listed_flow|_on_listed_checked` (0), `pcm_apply_install` (3), `kicad_running_strict` (3), `def kind_count` (1), `READING_KICAD_TEXT` in status.py (4), `INSTALLED_IN_KICAD_TEXT|SECOND_COPY_TEXT` in catalog_dialog.py (4), `def test_kicad_started_during_the_preview` (1), `def test_kicad_check_failed_refuses` (1), `catalog.download_offline` in catalog_dialog.py (1), `def test_kicad_way_clashes_are_listed` (1), `KICAD_CLASH_NOTE` in catalog_pages.py (2)
- The three automated commands of the plan pass; the quick parallel run is left to the orchestrator

---
*Phase: 17-library-catalog*
*Completed: 2026-11-30*
