---
phase: 17-library-catalog
plan: 35
subsystem: catalog
tags: [kicad, plugin-content-manager, catalog-window, details-page, second-copy, add-by-url, addons]

requires:
  - phase: 17-library-catalog
    provides: "17-32 KicadView, Row.kicad/offer, State.INSTALLED_IN_KICAD/SECOND_COPY, Listing.repo_keys; 17-33 kicad_pcm.library_names; 17-34 _is_kicad_row, _action_block(kicad=True), catalog_pages.kind_count, the KiCad-way cells"
provides:
  - "SECOND_COPY_STRIP and the second-copy Remove through the existing plan_remove / apply_remove (D-44)"
  - "The Details page of KiCad-way rows: KICAD_LIBRARIES_TEXT, KICAD_VARS_TEXT, KICAD_VERSION_TEXT, KICAD_UPDATES_CURRENT_TEXT, KICAD_UPDATES_COPY_TEXT, KICAD_UPDATES_NEWER_TEXT, KICAD_PINNED_TEXT, INSTALLED_IN_KICAD_STRIP, OTHER_LIST_TEXT"
  - "The buttons by state of KiCad-way rows (Update and Remove shown and enabled, not yet wired: 17-36)"
  - "KicadView.libraries: (symbol libraries, footprint libraries) of every installed library package whose folders exist"
  - "ops.ON_KICAD_LIST_TEXT and the catalog.on_kicad_list refusal of check_repository (D-44)"
  - "addons: a listing is not addable only without a version (kicad_pcm.NO_VERSION_TEXT); the D-33 reasons are gone"
affects: [17-36, 17-37]

actuals:
  tokens: 18300
  tasks: 3
  commits: 6
plan_head_before: 65c19745cbaafd6b48e1cb4fd1172b81a2dc7b9d
plan_head_after: eea4ca6220136c35219d8ad69c8c94628172d64b
commits: 6

tech-stack:
  added: []
  patterns:
    - "A KiCad-way row's Details read KiCad's record (row.kicad), KiCad's offer (row.offer) and the view's library counts; nothing of KiCad's add-on folder is measured on the GUI thread or anywhere else"
    - "Buttons of a KiCad-way row are gated by _action_block(kicad=True): a job, a finishing change or an outside block, never Git or catalog.json"
    - "check_repository matches a typed address against every listing's repo_keys, git address and page before any GitHub lookup"

key-files:
  created:
    - .planning/phases/17-library-catalog/17-35-SUMMARY.md
  modified:
    - kicad_lib_manager/widgets/catalog_dialog.py
    - kicad_lib_manager/catalog/kicad_pcm.py
    - kicad_lib_manager/catalog/ops.py
    - kicad_lib_manager/catalog/addons.py
    - tests/test_catalog_dialog_kicad.py
    - tests/test_catalog_dialog_geometry.py
    - tests/test_kicad_pcm.py
    - tests/test_catalog_ops.py
    - tests/test_catalog_addons.py
    - tests/test_catalog_dialog.py
    - tests/test_catalog_status.py

key-decisions:
  - "Path variables read KICAD_VARS_TEXT for every KiCad-way row, installed or not (D-39: none is ever offered), replacing the D-33 'Known after it is added' of a not-installed listing"
  - "The Details size of a KiCad-way row is KiCad's install size (_on_disk is used for the Details too): before this plan an installed KiCad-way row's Details queued a measurement of KiCad's whole add-on folder"
  - "A second copy is sized on disk like any ThirdParty folder (_on_disk includes SECOND_COPY): its Size is what Remove deletes, not the listing's install size"
  - "Installed in KiCad rows show their version (with the install date) and KiCad's add-on folder, no Updates row and no buttons; their strip names KiCad's repository_name, 'another list' when the record names none"
  - "CheckedRepo.listing is removed rather than left always None, with LISTING_SPACE_FACTOR and the listing branches of _checked_source and plan_add"
  - "A listing's url stays the GitHub git address (now only shown and matched, never cloned); a listing kept elsewhere keeps url '' and its page"
  - "Listing.addable is False only when the package has no parsed version; every other installability reason is KiCad's (kicad_view)"

patterns-established:
  - "KICAD_LIBRARIES_TEXT is filled with catalog_pages.kind_count for each kind ('1 symbol library, 1 footprint library'); the git rows' Libraries text is unchanged"

requirements-completed: [CAT-01, CAT-03, CAT-09, CAT-10]

coverage:
  - id: D1
    description: "Tracer: an old ThirdParty clone of a library of KiCad's list reads '⚠ Problem: second copy', its strip names the listing, only Remove This Library shows, the existing Remove page deletes the folder and the catalog.json entry, the row leaves and the 4ms row of KiCad's list stays Not installed; nothing goes into KiCad's add-on folder"
    requirement: CAT-01
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_tracer_second_copy"
        status: pass
    human_judgment: false
  - id: D2
    description: "Details of an installed KiCad-way library: Listed in, Size from KiCad's install size (nothing measured), Libraries in the number's form from KiCad's add-on folder, Path variables 'None needed', Installed version '1.0 (added 2026-10-21)', Updates live and kept-copy, Folder = the add-on folder, Update disabled 'Already up to date.', Remove enabled without Git"
    requirement: CAT-01
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_details_of_an_installed_kicad_way_library"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_kicad_view_counts_the_libraries_of_installed_library_packages"
        status: pass
    human_judgment: false
  - id: D3
    description: "Update available (strip with both versions, Update primary and enabled, Updates 'KiCad's add-on list has version 1.1'), pinned (KICAD_PINNED_TEXT, Update disabled with PINNED_TIP, Remove enabled), Installed in KiCad (strip, no buttons), Cannot be added yet (reason line and tooltip, no button), KiCad's settings not found (rows not addable with the reason; Würth and Add by URL still work)"
    requirement: CAT-01
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_update_available_details"
        status: pass
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_pinned_details"
        status: pass
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_installed_in_kicad_details"
        status: pass
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_cannot_be_added_yet_details"
        status: pass
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_kicad_settings_not_found"
        status: pass
    human_judgment: false
  - id: D4
    description: "Backstop: a 60-character name and a 151-character add-on folder wrap or elide on the Details page at 760 x 520 and 900 x 640; Update and Remove stay whole and inside the window, no horizontal scroll, the window stays within 900 px"
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_geometry.py#test_kicad_way_details_at_their_limits"
        status: pass
    human_judgment: false
  - id: D5
    description: "Add by URL of a repository on KiCad's list (address, .git, /tree/main, other letter case, a repository named only by a version's GitHub download address) is refused with catalog.on_kicad_list and the pointer text before any GitHub lookup; an address of no listing is still looked up; the URL page shows the pointer as its ✖ row and stays editable"
    requirement: CAT-03
    verification:
      - kind: unit
        ref: "tests/test_catalog_ops.py#test_add_by_url_of_a_listed_repository_is_refused"
        status: pass
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_kicad.py#test_url_page_points_at_the_row"
        status: pass
    human_judgment: false
  - id: D6
    description: "The D-33 not-addable reasons retire: KiKit, Kikakuka, Nuova Elettronica and the add-ons kept on other hosts are addable listings with url and page kept for display; CB-KiCAD-Libraries and a package with no version are not addable with kicad_pcm.NO_VERSION_TEXT"
    requirement: CAT-09
    verification:
      - kind: unit
        ref: "tests/test_catalog_addons.py#test_every_listing_with_a_version_is_addable"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_addons.py#test_a_listing_without_a_version_is_not_addable"
        status: pass
    human_judgment: false
  - id: D7
    description: "The wording of the Details page of KiCad-way rows and of the second-copy strip reads well to the owner on a real KiCad installation"
    verification: []
    human_judgment: true
    rationale: "Plain-language wording of new strips and rows is a judgment call; the tests pin the texts, not how they read together"

duration: 16min
completed: 2026-11-30
status: complete
---

# Phase 17 Plan 35: KiCad-way Details, second copies and the Add by URL pointer Summary

**The catalog window now shows every state of a library of KiCad's list for what it is: an old ThirdParty clone reads Problem: second copy and is removed through the existing Remove page, installed KiCad-way libraries show KiCad's version, install date, library counts, updates and add-on folder with Update and Remove (never gated on Git), Installed in KiCad rows are read-only with a strip, and an address typed into Add by URL that KiCad's list knows points to its row instead of making a second copy. The D-33 program, other-host, packed-file and no-link refusals are gone: only a package with no version is not addable.**

## Performance

- **Duration:** about 16 min
- **Started:** 2026-11-30T16:30:02Z
- **Completed:** 2026-11-30T16:46Z
- **Tasks:** 3 (1 tracer, 2 auto; all TDD)
- **Files modified:** 11

## Accomplishments

- Tracer (Task 1): the second copy from its row through the existing Remove page; no automatic move (D-44).
- Task 2: the Details page and buttons of every KiCad-way state, `KicadView.libraries`, the geometry backstop.
- Task 3: `catalog.on_kicad_list` in `check_repository`; the D-33 listing branch of ops and the D-33 reasons of addons removed.

## The surface as coded (for 17-36 and 17-37)

**Details texts (`widgets/catalog_dialog.py`)**

| Constant | Text |
|----------|------|
| `SECOND_COPY_STRIP` | `⚠ This folder is a copy of {name} that an earlier version of this app downloaded into ThirdParty. {name} now installs into KiCad's add-on folder, so this copy is a second one. Remove This Library deletes it after you confirm; then add {name} from its own row.` (amber strip; `{name}` is the listing's name) |
| `KICAD_LIBRARIES_TEXT` | `{symbols}, {footprints}`, each `kind_count(n, kind)` |
| `KICAD_VARS_TEXT` | `None needed: KiCad finds the 3D models of its add-ons itself.` |
| `KICAD_VERSION_TEXT` | `{version} (added {date})` (local date of `install_timestamp`; the version alone when the record has none) |
| `KICAD_UPDATES_CURRENT_TEXT` | `Up to date with KiCad's add-on list` |
| `KICAD_UPDATES_COPY_TEXT` | `KiCad's add-on list from {date}: up to date` |
| `KICAD_UPDATES_NEWER_TEXT` | `KiCad's add-on list has version {version}` |
| `KICAD_PINNED_TEXT` | `Pinned in KiCad, so the app does not update it. Unpin it in KiCad's Plugin and Content Manager to update it here.` |
| `INSTALLED_IN_KICAD_STRIP` | `This library was installed with KiCad's Plugin and Content Manager from {repository}. The catalog leaves it to KiCad: update or remove it there.` (bordered, muted; `OTHER_LIST_TEXT` = `another list` when no repository name) |
| `UPDATE_STRIP` (existing) | `⚠ A newer version is available ({installed} -> {available}).` with KiCad's record version and the offer's version |

**Rows of the Details page of a KiCad-way row** (`_is_kicad_row`: no curated entry, no catalog.json entry, a listing or a KiCad record)

| Row | Not installed | Installed / Update available | Folder missing | Installed in KiCad |
|-----|---------------|------------------------------|----------------|--------------------|
| Repository | the listing's page | the listing's page | the listing's page | hidden (no listing) |
| Listed in | KiCad's add-on list (with the copy's date offline) | same | same | hidden |
| Size | `about {n} MB` / `Unknown` (KiCad's install size) | same, never measured | same | from the record's install size |
| Libraries | `Known after it is added` | counted from KiCad's add-on folder | `Known after it is added` | counted |
| Path variables | `KICAD_VARS_TEXT` | `KICAD_VARS_TEXT` | `KICAD_VARS_TEXT` | `KICAD_VARS_TEXT` |
| Installed version | hidden | `KICAD_VERSION_TEXT` | hidden | `KICAD_VERSION_TEXT` |
| Updates | hidden | pinned / newer / live / copy (Not checked yet when KiCad's list is not read) | hidden | hidden |
| Folder | hidden | KiCad's add-on folder | KiCad's add-on folder | KiCad's add-on folder |

**Buttons by state** (`_fill_details`, `_refresh_detail_buttons`; a KiCad-way button waits only for a job, a finishing change or an outside block)

- Not installed, addable: Add This Library. Cannot be added yet: none (reason under the description and as the cell tooltip).
- Installed: Update This Library (disabled; tooltip `Already up to date.` or `PINNED_TIP` for a pinned package) and Remove This Library.
- Update available: Update This Library (primary, enabled) and Remove This Library; strip with both versions.
- Problem: folder missing: Reinstall This Library and Remove This Library.
- Installed in KiCad: no button; `INSTALLED_IN_KICAD_STRIP`.
- Problem: second copy (catalog.json clone): Remove This Library only, through the git-path `plan_remove` / `apply_remove` (Git and catalog.json gate it like any catalog.json Remove); outcome `where="collection"`.
- **Not wired yet:** `_on_update_clicked` and `_on_remove_clicked` still return early for a KiCad-way row (no catalog.json entry). Plan 17-36 sends them to the KiCad-way update and remove flows.

**`catalog/kicad_pcm.py`**: `KicadView.libraries: Mapping[str, tuple[int, int]]`, filled by `kicad_view` for every record with `package_type == "library"` and `present`, through `library_names(setup.third_party, folder_id(identifier))`.

**`catalog/ops.py`**: `ON_KICAD_LIST_TEXT = "This library is on KiCad's add-on list, so it is installed the way KiCad installs it. Select {name} in the list to add it."`; `check_repository` returns `Issue(ERROR, "catalog.on_kicad_list", ...)` after the catalog.json and curated duplicate checks and before `repo_info`, for any listing whose `repo_keys`, git address or page holds the address's repository key. `_listing_keys` now returns `(*repo_keys, url key, page key)`.

**Removed (D-33 code)**: `CheckedRepo.listing`, the listing branch of `_checked_source` and of `plan_add`, `ops.LISTING_SPACE_FACTOR`, the `catalog.not_addable` refusal; in `addons.py` `PROGRAM_REPOSITORIES`, `_packed`, `_INSTEAD`, `PROGRAM_TEXT`, `OTHER_HOST_TEXT`, `PACKED_TEXT`, `NO_LINK_TEXT`. `_classify(resources, versions)` now gives `(url, page, addable, reason)` with addable False only for no parsed version (`kicad_pcm.NO_VERSION_TEXT`).

## Task Commits

1. **Task 1 (tracer): second copy** - `b8113f5` (test, RED), `5ae88ad` (feat, GREEN)
2. **Task 2: Details and buttons of KiCad-way rows** - `e29acf2` (test, RED), `6ef96e8` (feat, GREEN)
3. **Task 3: Add by URL pointer, D-33 reasons retired** - `45e01dd` (test, RED), `eea4ca6` (feat, GREEN)

**Plan metadata:** the docs commit that holds this file, then the STATE and ROADMAP commit.

## TDD Gate Compliance

Every task has a `test(17-35)` commit followed by a `feat(17-35)` commit. RED evidence (run with `-n 0`): Task 1 failed on the missing `cd.SECOND_COPY_STRIP` after the row and status assertions passed (the planned strip, not a fixture or import fault); Task 2 failed in 7 tests on the planned behaviour (the Details size read `Calculating...`, the KiCad-way update strip was empty, the new constants and `KicadView.libraries` were missing), and `test_kicad_settings_not_found` passed already (a guard of existing behaviour); Task 3 failed in 4 tests (GitHub was asked for a listed address, KiKit and CB kept the D-33 addable values, the URL page showed the old outcome).

## Files Created/Modified

- `kicad_lib_manager/widgets/catalog_dialog.py` - second-copy strip and Remove; KiCad-way Details rows, strips and buttons; `_on_disk` used for the Details size
- `kicad_lib_manager/catalog/kicad_pcm.py` - `KicadView.libraries`
- `kicad_lib_manager/catalog/ops.py` - `catalog.on_kicad_list`, the listing path removed
- `kicad_lib_manager/catalog/addons.py` - D-33 reasons removed, docstring for D-38 and D-44
- `tests/test_catalog_dialog_kicad.py` - tracer, Details tests, URL page pointer
- `tests/test_catalog_dialog_geometry.py` - KiCad-way backstop
- `tests/test_kicad_pcm.py` - library counts of the view
- `tests/test_catalog_ops.py`, `tests/test_catalog_addons.py` - D-33 tests rewritten
- `tests/test_catalog_dialog.py`, `tests/test_catalog_status.py` - assertions that contradicted the new contract

## Tests removed and added

- Removed (test_catalog_ops.py): `test_listing_licence_fallback`, `test_listing_licence_from_github_wins`, `test_listing_sizes`, `test_listing_source_rule`, `test_url_of_a_listed_repository`, `test_url_of_a_not_addable_listing_is_refused`. Kept: `test_an_installed_listing_is_already_listed`.
- Removed (test_catalog_addons.py): `test_program_repositories_are_not_addable`, `test_other_hosts_are_not_addable`, `test_packed_file_in_the_repository_is_not_addable`, `test_raw_file_links_of_the_same_repository_are_packed`. Rewritten: `test_link_rules` (url and page only).
- Rewritten: `test_kicad_way_status_cells` and `test_listing_details` (test_catalog_dialog.py), `test_listing_rows_can_be_added_only_by_kicads_offer` (test_catalog_status.py: a listing flipped to not addable still follows its offer).
- Added: `test_tracer_second_copy`, `test_details_of_an_installed_kicad_way_library`, `test_update_available_details`, `test_pinned_details`, `test_installed_in_kicad_details`, `test_cannot_be_added_yet_details`, `test_kicad_settings_not_found`, `test_url_page_points_at_the_row`, `test_kicad_view_counts_the_libraries_of_installed_library_packages`, `test_kicad_way_details_at_their_limits`, `test_add_by_url_of_a_listed_repository_is_refused`, `test_every_listing_with_a_version_is_addable`, `test_a_listing_without_a_version_is_not_addable`. `tests/fixtures/addons/packages.json` is unchanged.

## Decisions Made

See `key-decisions` above.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The Details page of an installed KiCad-way row measured KiCad's whole add-on folder**
- **Found during:** Task 2 (RED: the Size row read `Calculating...`)
- **Issue:** `_fill_details` used its own `installed or NOT_IN_CATALOG` test for the size on disk, not `_on_disk`, so selecting an installed KiCad-way row queued a measurement of KiCad's add-on folder.
- **Fix:** `_fill_details` uses `_on_disk(row)`.
- **Committed in:** 6ef96e8

**2. [Rule 3 - Blocking] Tests that contradicted the new contract**
- `tests/test_catalog_dialog.py` (`test_kicad_way_status_cells`, `test_listing_details`) and `tests/test_catalog_status.py` (`test_listing_rows_can_be_added_only_by_kicads_offer`, which relied on KiKit's D-33 `addable is False`) are not in the plan's files; they were updated to D-39, D-40 and D-38. Committed in e29acf2 and eea4ca6.

**3. [Rule 3 - Blocking] The URL-page test needed a net stand-in with `allow_file`**
- The real `check_repository` reads `net.allow_file`; the test's `NetStatus` uses `SimpleNamespace(allow_file=False)`. Committed in eea4ca6.

### Notes

- `org.example.broken` (named in the plan's Task 3 behaviour) is never a listing: its name is a number, so `parse_packages` skips it. The test asserts that, and covers the no-version rule with CB-KiCAD-Libraries and a synthetic package.
- `CheckedRepo.listing` was removed rather than kept at None (the plan's "stays None"): nothing reads it any more.
- **The quick parallel run** (Task 3 acceptance) is left to the orchestrator's post-wave gate, as instructed. The three automated commands of the plan pass (50, 157 and 300 tests), and a wider run of 13 more catalog modules passed (507 tests: test_catalog_status, _curated, _dialog, _validate, _names, test_main_window_catalog, _catalog_jobs, test_catalog_dialog_update, _geometry, test_kicad_pcm, test_pcm_ops, test_scan_addons, test_catalog_pages).

**Total deviations:** 1 auto-fixed bug (Rule 1), 2 blocking test fixes (Rule 3). **Impact:** correctness of the Details size; no scope creep.

## Issues Encountered

A bash heredoc holding a long Python edit script failed to parse in this shell; the script was written with the Write tool into the scratchpad and run from there.

## Known Stubs

| File | Line | Reason |
|------|------|--------|
| kicad_lib_manager/widgets/catalog_dialog.py | 2638 (`_on_update_clicked`), 2754 (`_on_remove_clicked`) | Update This Library and Remove This Library show and are enabled for rows KiCad's record holds, as the plan's buttons-by-state require, but a click returns early (both handlers still require a catalog.json entry). Plan 17-36 wires the KiCad-way update and remove flows. Recorded in `.planning/WINDOWS.md` (entry 3). |

## Threat Flags

None. The surface is the plan's threat model: Add by URL of a listed repository is refused before any lookup (T-17-103), Installed in KiCad rows have no buttons and pinned rows have Update disabled (T-17-104), and a second copy is flagged and removed only after the existing confirmation, never moved (T-17-105).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

17-36 wires `_on_update_clicked` and `_on_remove_clicked` for KiCad-way rows (`_is_kicad_row(row) and row.kicad is not None`); the buttons, their enabled state and tooltips are in place. 17-37 updates the User Guide and CLAUDE.md: the D-33 "Cannot be added yet" reasons (program repository, other host, packed file, no link) no longer exist, Add by URL of a listed repository now points to the row, and the Details of KiCad-way rows read as above.

## Self-Check: PASSED

- All 11 modified files exist; commits `b8113f5`, `5ae88ad`, `e29acf2`, `6ef96e8`, `45e01dd`, `eea4ca6` are ancestors of HEAD on `main`
- Acceptance greps: `SECOND_COPY_STRIP` in catalog_dialog.py (2), `def test_tracer_second_copy` (1), `KICAD_VARS_TEXT` (2), `INSTALLED_IN_KICAD_STRIP` (3), `def test_pinned_details` (1), `KICAD_LIBRARIES_TEXT` (2), `catalog.on_kicad_list` in ops.py (2), `PROGRAM_REPOSITORIES` in addons.py (0), `def test_add_by_url_of_a_listed_repository_is_refused` (1)
- The three automated commands of the plan pass; the quick parallel run is left to the orchestrator

---
*Phase: 17-library-catalog*
*Completed: 2026-11-30*
