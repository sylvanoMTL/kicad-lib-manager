---
phase: 17-library-catalog
plan: 32
subsystem: catalog
tags: [kicad, plugin-content-manager, version-rules, add-on-list, status-rows]

requires:
  - phase: 17-library-catalog
    provides: "17-28 kicad_pcm (KicadSetup, InstalledPackage, KicadView, kicad_view), status.Row.kicad; 17-29 curated list without SparkFun; 17-30 the checked download; 17-27 addons.Listing and the fixture of KiCad's list"
provides:
  - "addons.Listing.package_json, .versions, .repo_keys"
  - "kicad_pcm: PackageVersion, parse_versions, version_key, compatible, preferred_version, find_version, update_version, version_label, Offer, install_reason and the five reason texts; KicadView.offers and .updates; kicad_view(setup, installed, listings)"
  - "status: State.INSTALLED_IN_KICAD, State.SECOND_COPY, Row.offer, and the KiCad-way rows when row_statuses gets a view"
affects: [17-33, 17-34, 17-35, 17-36]

actuals:
  tokens: 15000
  tasks: 3
  commits: 3
plan_head_before: 50b586230b6720386af238548b2d170cdcb05234
plan_head_after: 6820a93b04cff883d06767639983973e6db13fda
commits: 3

tech-stack:
  added: []
  patterns:
    - "status reads KiCad's view by attribute (installed, offers, updates, setup); it never imports kicad_pcm"
    - "version rules in one module (kicad_pcm) shared by the listing parser, the view and the later install and update plans"
    - "a KiCad-way row has one home: Row.kicad (installed_packages.json) or Row.entry (catalog.json), never both"

key-files:
  created: []
  modified:
    - kicad_lib_manager/catalog/addons.py
    - kicad_lib_manager/catalog/kicad_pcm.py
    - kicad_lib_manager/catalog/status.py
    - tests/test_catalog_status.py
    - tests/test_kicad_pcm.py
    - tests/test_catalog_addons.py
    - tests/test_catalog_layering.py

key-decisions:
  - "InstalledPackage gains license, install_size and versions (the record's own versions, compare=False), so the record's versions are searched before the list's (D-47) and an INSTALLED_IN_KICAD row has its licence and size, without status reading raw JSON"
  - "update_version takes the installed status and version separately plus an epoch keyword, and find_version(current, *version_sets) does the record-before-list lookup; kicad_view joins them"
  - "A version with a status KiCad does not know, or a platform list that cannot be read, is skipped: a restriction that cannot be read is never read as every system"
  - "A listing row with a view reads from KiCad's record only: an unreadable catalog.json and a same-named stray ThirdParty folder do not change it"
  - "For an UPDATE_AVAILABLE row Row.offer is the offer with the update's version (replace of the install offer), so the row says which version an update puts in place"

patterns-established:
  - "NOT_FOR_KICAD_TEXT is the one reason added to the plan's five: a version limited by kicad_version_max that excludes this KiCad is not 'needs a newer KiCad'"

requirements-completed: [CAT-09, CAT-10, CAT-01, CAT-07]

coverage:
  - id: D1
    description: "With the real fixture of KiCad's list and a KiCad record, SparkFun at an older stable version reads Update available with the newer version, an unrecorded listing reads Not installed and installable, every listing row is keyed by KiCad's identifier"
    requirement: CAT-09
    verification:
      - kind: unit
        ref: "tests/test_catalog_status.py#test_tracer_rows_from_kicads_record"
        status: pass
    human_judgment: false
  - id: D2
    description: "A listing carries the package as JSON text, its parsed versions and the repository keys of its GitHub links and download addresses; malformed versions are skipped"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_catalog_addons.py#test_parse_versions_skips_what_is_malformed_and_keeps_the_order"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_addons.py#test_repo_keys_hold_every_github_link_and_every_github_download_address"
        status: pass
    human_judgment: false
  - id: D3
    description: "KiCad's version rules: sort key, compatibility, preferred version (stable first, deprecated never), update version (compatible, newer, at least as stable, none when the installed version is unknown), record before list"
    requirement: CAT-07
    verification:
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_version_key"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_compatibility"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_preferred_version"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_update_version"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_updates_follow_the_record_and_the_list"
        status: pass
    human_judgment: false
  - id: D4
    description: "A listing that cannot be installed says why: no version, needs a newer KiCad, not for this system, no safe address, no check value, KiCad's settings or record unreadable; the 10 fixture libraries with versions resolve on KiCad 10"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_install_reasons"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_fixture_libraries_resolve_on_kicad_10"
        status: pass
    human_judgment: false
  - id: D5
    description: "Installed in KiCad (another repository, or no longer listed), Problem: second copy (add-on id or repository key, also with the folder gone), pinned reads Installed with no update, plugins and themes give no row, one home per row"
    requirement: CAT-01
    verification:
      - kind: unit
        ref: "tests/test_catalog_status.py#test_installed_in_kicad_rows"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_status.py#test_second_copy"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_status.py#test_pinned_is_installed_without_update"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_status.py#test_every_row_has_one_home"
        status: pass
    human_judgment: false
  - id: D6
    description: "Without a KicadView the status rows behave as before this plan (the window passes one from plan 17-34 on)"
    requirement: CAT-01
    verification:
      - kind: unit
        ref: "tests/test_catalog_status.py#test_without_a_view_nothing_changes"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_dialog.py and tests/test_main_window_catalog.py (unchanged, run in the plan's third command)"
        status: pass
    human_judgment: false

duration: 35min
completed: 2026-11-30
status: complete
---

# Phase 17 Plan 32: KiCad's add-on list as installable packages and the catalog's statuses from KiCad's record Summary

**KiCad's version rules (order, compatibility, preferred and update version, the plain reasons a library cannot be installed) now sit in `kicad_pcm`, the add-on listings carry their package, versions and repository keys, and `row_statuses(..., kicad=view)` gives every library of KiCad's list its own identifier-keyed row (Not installed, Installed, Update available, Folder missing), flags old clones as second copies and shows what KiCad installed elsewhere as read-only.**

## Performance

- **Duration:** about 35 min
- **Completed:** 2026-11-30
- **Tasks:** 3 (1 tracer, 2 auto), all `tdd="true"` in a `type: execute` plan
- **Files modified:** 7 (all modified, none created)

## Accomplishments

- Tracer (D-40): the real fixture of KiCad's list plus a KiCad record holding SparkFun at 9.0.0 gives, through `kicad_view` and `row_statuses`, SparkFun as Update available with `row.offer.version` 10.0.0, 4ms as Not installed and installable with offer 1.1.0, Circuit Breakers as not addable with the no-version reason, every row keyed by its identifier.
- Version rules (D-47) in `kicad_pcm`: sort key `(epoch, major, minor, patch)` read like wxAtoi; compatible = minimum at most the KiCad found (patch 0), maximum (missing parts 999) at least it, system listed or none; install the newest compatible stable version, else the newest testing or development one (labelled), never a deprecated one; an update only to a compatible, newer, at least as stable, not deprecated version, none for a pinned package, none when the installed version is in neither the record nor the list.
- Statuses (D-40, D-44): `INSTALLED_IN_KICAD` for a library-type record of another repository or of the official one no longer listed (licence and size from the record); `SECOND_COPY` for a `catalog.json` entry whose add-on id is a listed identifier or whose address is one of a listing's repository keys, also with its folder gone; plugins, colour themes and other package types give no row; a listing is never merged into a clone again.

## Module surface as coded (for 17-33 to 17-36)

**`catalog/kicad_pcm.py`**

- `PackageVersion(version, status, kicad_version, kicad_version_max="", platforms=(), download_url="", download_sha256="", download_size=None, install_size=None, version_epoch=0, keep_on_update=False)` (frozen; `platforms` lower case, `download_sha256` lower case or `''`, a download address longer than 300 characters or with a space reads as `''`).
- `parse_versions(raw) -> tuple[PackageVersion, ...]` (skips: no text version/status/kicad_version, status not in `STATUS_ORDER`, unreadable platform list, `kicad_version_max` not text; sizes are ints at least 0, not bool).
- `version_key(version, epoch=0)`, `compatible(version, kicad, platform)`, `preferred_version(versions, kicad, platform)`, `find_version(current, *version_sets)` (first set that holds `current`), `update_version(installed_status, current, versions, kicad, platform, *, epoch=0)`, `version_label(version)` (`''`, `testing version`, `development version`, `deprecated version`). `kicad` is `(major, minor, 0)`; `platform` is `KicadSetup.platform`.
- `Offer(version: PackageVersion | None, reason: str)`; `install_reason(versions, setup, installed) -> str` (the Issue text of a setup or record problem first, then the order below). Texts: `NO_VERSION_TEXT` (also when every version is deprecated), `NEEDS_KICAD_TEXT` (`{version}` = `10.0`), `NOT_FOR_KICAD_TEXT` (`No version of this library works with KiCad {version}.`, the one extra: all excluded by `kicad_version_max`), `NOT_FOR_SYSTEM_TEXT`, `NO_ADDRESS_TEXT` (the chosen version's address is not https with a DNS host name, no user name, port or IP literal), `NO_CHECK_TEXT`.
- `InstalledPackage` gained `license`, `install_size` (bytes of the installed version) and `versions` (the record's own, `compare=False`).
- `KicadView(setup, issue, installed, offers={}, updates={})`; `kicad_view(setup, installed, listings=())`: `offers[identifier] = Offer(preferred_version, install_reason)` for every listing (with a setup Issue: `Offer(None, issue.text)` and an empty `installed`; with a record Issue the offers carry that Issue's text); `updates[identifier]` = the update version for each installed listed library that is official, not pinned and type `library`, whose installed version is found in the record's versions or the list's.

**`catalog/addons.py`**: `Listing(..., package_json='', versions=(), repo_keys=())`. `package_json` is `json.dumps(package, ensure_ascii=False, sort_keys=True)`; `versions` are `PackageVersion` values in the list's order; `repo_keys` are `urls.repo_key` of every GitHub link under the `LINK_KEYS` keys (in that order) then the repository of every `github.com/<owner>/<repo>/releases/...` download address, without repeats. `addable` and `reason` keep their old meaning (the window uses them until 17-34).

**`catalog/status.py`**: `State.INSTALLED_IN_KICAD`, `State.SECOND_COPY`; `Row.offer` (None without a view). With a view:

| Row | id | state | `kicad` | `entry` | `offer` | origin |
|-----|----|-------|---------|---------|---------|--------|
| listing, not recorded | identifier | NOT_INSTALLED | None | None | `view.offers[id]` (`addable` = no reason, `reason` = its reason) | addon |
| listing, recorded, folders present | identifier | INSTALLED, or UPDATE_AVAILABLE when `view.updates` has it | InstalledPackage | None | offer; for UPDATE_AVAILABLE the offer with the update's version and no reason | addon |
| listing, recorded, folders gone | identifier | FOLDER_MISSING | InstalledPackage | None | offer | addon |
| record of another repository, or official and unlisted (library type only) | identifier | INSTALLED_IN_KICAD | InstalledPackage | None | None | kicad |
| catalog.json entry of a listed library | entry id | SECOND_COPY | None | the entry | None (`listing` = the matching listing, `addable` False) | url |
| other entries, curated, stray folders | as before | as before | None | as before | None | as before |

`folder` of every KiCad-way row is KiCad's add-on folder (`view.setup.third_party`). A pinned record reads INSTALLED. `catalog.addons` may import `catalog.kicad_pcm` (layering entry added); status still reads the view by attribute only.

## Task Commits

1. **Task 1: tracer, the listing fields, KiCad's version rules and the KiCad-way status rows** - `e5aa997` (feat)
2. **Task 2: version rules, reasons and listing fields pinned by tests** - `9549eee` (test)
3. **Task 3: the KiCad-way states pinned by tests** - `6820a93` (test)

**Plan metadata:** the docs commit that holds this file, STATE.md and ROADMAP.md.

## Files Created/Modified

- `kicad_lib_manager/catalog/kicad_pcm.py` - version rules, offers, install reasons, KicadView with offers and updates
- `kicad_lib_manager/catalog/addons.py` - Listing.package_json, versions, repo_keys
- `kicad_lib_manager/catalog/status.py` - the two states, Row.offer, the KiCad-way rows
- `tests/test_catalog_status.py`, `tests/test_kicad_pcm.py`, `tests/test_catalog_addons.py`, `tests/test_catalog_layering.py`

## Decisions Made

See `key-decisions` above.

## Deviations from Plan

### Auto-fixed Issues

None as bug fixes. Execution notes:

1. **[Plan fidelity] The tracer carried the whole path.** The tracer needs the version rules, the offers and the KiCad-way statuses to give its answers, so Task 1's commit holds all the code of the plan; Tasks 2 and 3 are test-only commits that pin the rules (as in 17-30 Task 3). The plan is `type: execute`; no separate failing-test commit exists. After writing, the tests were checked to be non-vacuous by breaking `update_version`, `install_reason` and the update status rule one at a time (the named tests failed each time).
2. **[Scope] Extra fields on `InstalledPackage`** (`license`, `install_size`, `versions`) and the extra `find_version` and `NOT_FOR_KICAD_TEXT`: needed for "the record's own versions are searched first" and for an INSTALLED_IN_KICAD row's licence and size; the plan did not list them.
3. **[Scope] `pcm_ops.plan_install` still uses its first-stable version choice.** The plan's files do not include `pcm_ops.py`; plan 17-33 replaces it with `kicad_pcm.preferred_version`.
4. **[Scope] The whole quick suite was not run by me.** The orchestrator keeps the post-wave gate and the run was refused; the plan's three automated commands (`tests/test_catalog_status.py tests/test_catalog_addons.py tests/test_catalog_layering.py tests/test_pcm_ops.py`, `tests/test_kicad_pcm.py tests/test_catalog_addons.py tests/test_catalog_status.py`, `tests/test_catalog_status.py tests/test_catalog_dialog.py tests/test_main_window_catalog.py`) pass, as do `test_corpus_audit`, `test_custom_literals`, `test_catalog_validate`, `test_pcm_zip`, `test_pcm_download`.
5. **[Duplication] `kicad_pcm._safe_https` repeats the shape of `pcm_download.safe_address`** (https, DNS host, no user name, port or IP literal) because `kicad_pcm` may not import a network module. It is deliberately a little weaker (no label or top-level-domain regexes); the downloader checks the address again before the first request and on every redirect.

**Total deviations:** 0 auto-fixed bugs; 5 execution notes. **Impact:** none on the plan's behaviour or artifacts.

## Issues Encountered

Two `bash` heredocs that held long Python or test text failed to parse in this shell (unexpected EOF); the text was written with the Write tool and applied with small scripts instead.

## Known Stubs

None.

## Threat Flags

None. The surface is the one of the plan's threat model (T-17-91 to T-17-94): pinned records and other repositories never get an update; the no-check-value reason stops an install; every list field is type-checked and capped; an old clone is flagged, not merged.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

17-33 can call `preferred_version`, `update_version`, `install_reason`, `find_version` and read `PackageVersion.keep_on_update`; 17-34 can build `KicadView` with `kicad_view(setup, installed, listings)` and pass it to `row_statuses`; 17-35 and 17-36 read `Row.offer`, `Row.kicad` and `view.updates`. The window still passes no view until 17-34, so nothing the owner sees has changed. `CLAUDE.md` is untouched.

## TDD Gate Compliance

The tasks carry `tdd="true"` but the plan is `type: execute`, so no plan-level gate applies. No separate `test(17-32)` RED commit precedes the code (see execution note 1).

## Self-Check: PASSED

- Modified files exist; commits `e5aa997`, `9549eee`, `6820a93` are ancestors of HEAD on `main`
- Acceptance greps: `package_json` in addons.py (2), `def parse_versions` (1), `def update_version` (1), `def test_tracer_rows_from_kicads_record` (1), `def test_fixture_libraries_resolve_on_kicad_10` (1), `INSTALLED_IN_KICAD|SECOND_COPY` in status.py (8), `def test_second_copy` (1)
- The three automated commands of the plan pass; the quick parallel run was left to the orchestrator

---
*Phase: 17-library-catalog*
*Completed: 2026-11-30*
