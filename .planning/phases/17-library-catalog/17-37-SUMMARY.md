---
phase: 17-library-catalog
plan: 37
subsystem: docs
tags: [user-guide, claude-md, readme, ui-spec, kicad-way, D-45]

requires:
  - phase: 17-library-catalog
    provides: "17-28 to 17-36: the KiCad way for KiCad's add-on list (install, update, remove, reinstall, statuses, Details, the KiCad add-ons group, the startup check), with the texts as coded"
provides:
  - "User Guide catalog page for the KiCad way: new section 'Libraries from KiCad's add-on list', KiCad's version reasons under 'If a library cannot be added yet', the second copy, the Add by URL pointer, no path variable for KiCad's list"
  - "User Guide Library Tree page: the read-only KiCad add-ons group (D-41)"
  - "CLAUDE.md Library Catalog... bullets for D-38 to D-49, the Size rule of KiCad-way rows, the documents/ folder of --scratch-root, the KiCad-way modules in Repository Structure"
  - "README Libraries and licences and scratch paragraph brought to the same behaviour"
  - "17-UI-SPEC.md 'Addendum 2026-11-30: KiCad-list libraries the KiCad way (D-38 to D-49)'; the D-33 section and its CAT-10 sentence marked superseded"
affects: [17-38]

actuals:
  tokens: 26000
  tasks: 3
  commits: 7
plan_head_before: fe6ba1adce146514028646442e69b68382225af0
plan_head_after: 3482be495c4c3f0c207a465f1cfe7c4a90686147
commits: 7

tech-stack:
  added: []
  patterns:
    - "one claim pinned in every documentation surface by a doc test (tracer), then each surface completed"
    - "CRLF docs edited through scripts that normalise to LF in memory and write CRLF back"

key-files:
  created:
    - .planning/phases/17-library-catalog/17-37-SUMMARY.md
  modified:
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - README.md
    - .planning/phases/17-library-catalog/17-UI-SPEC.md
    - tests/test_help_dialog.py
    - tests/test_docs_split.py

key-decisions:
  - "The KiCad add-ons paragraph goes on the Library Tree page (the page with 'Each panel groups libraries by source'), as a paragraph without an h3, so the guide's outline numbers and the saved section keys stay as they were"
  - "The PCM_ names rule (D-34) is kept in the guide and CLAUDE.md for libraries added by web address only, because names.py and the Add preview still apply it to them; KiCad's list takes KiCad's lib_prefix names"
  - "The 'Cannot be added yet' status stays documented: it is still the cell of a listing KiCad cannot install here, now with KiCad's version reasons (no version, newer KiCad, no system, no safe address, no check value, settings not found)"
  - "The UI-SPEC rows for the KiCad way sit inside the addendum (one place for the D-38 to D-49 record); the existing rows are left as they are"

requirements-completed: [CAT-09, CAT-10, CAT-01]

coverage:
  - id: D1
    description: "Tracer (D-45): the KiCad-way claim (KiCad's add-on folder, KiCad's list of installed add-ons, carry on with KiCad's manager, plugins and colour themes left to KiCad) is in the User Guide, CLAUDE.md and README; both old 'never touched' / 'left alone' sentences are gone"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_catalog_page_says_where_kicads_list_installs"
        status: pass
      - kind: unit
        ref: "tests/test_docs_split.py#test_docs_install_kicads_list_the_kicad_way"
        status: pass
    human_judgment: false
  - id: D2
    description: "User Guide catalog page: sections in the new order with 'Libraries from KiCad's add-on list' (KiCad closed, backup, version, testing version, Names in KiCad, next start, pinned, Installed in KiCad, both sides, newest KiCad); KiCad's version reasons; second copy; URL pointer; no path variable; plain language kept"
    requirement: CAT-09
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_catalog_page_explains_kicads_way"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_catalog_page_explains_cannot_be_added_yet"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_catalog_page_problems_and_path_variables"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_catalog_page_plain_language"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_catalog_page_sections"
        status: pass
    human_judgment: false
  - id: D3
    description: "User Guide Library Tree page names the read-only KiCad add-ons group (no tick box, Generate Tables keeps KiCad's rows)"
    requirement: CAT-01
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_main_window_page_names_the_add_ons_group"
        status: pass
    human_judgment: false
  - id: D4
    description: "CLAUDE.md GUI Behavior and Running the GUI describe the built KiCad way (installed_packages.json, 3rdparty, newest KiCad, lib_auto_add, pinned, Libraries that leave KiCad, install size, KiCad adds, documents/); README the same; no workstation path"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_docs_split.py#test_docs_name_kicads_add_on_list"
        status: pass
      - kind: unit
        ref: "tests/test_docs_split.py#test_docs_name_the_scratch_switch_where_library_root_is"
        status: pass
      - kind: unit
        ref: "tests/test_docs_split.py#test_docs_hold_no_workstation_path"
        status: pass
      - kind: other
        ref: "env/Scripts/python.exe scripts/prepublish_scan.py --tree (clean, 579 files)"
        status: pass
    human_judgment: false
  - id: D5
    description: "17-UI-SPEC.md addendum records the KiCad-way states, Details rows with the Size rule ('not measured on disk'), pages, copy, counts in the number's form and UI Considerations rows; the D-33 section and CAT-10 sentence are marked superseded"
    requirement: CAT-01
    verification:
      - kind: other
        ref: "grep -c 'KiCad-list libraries the KiCad way' (2) and 'not measured on disk' (3) in 17-UI-SPEC.md"
        status: pass
    human_judgment: false
  - id: D6
    description: "How the rewritten User Guide catalog page reads to the owner next to the real windows"
    verification: []
    human_judgment: true
    rationale: "Plain-language reading of a long help page is a judgment call; the tests pin the claims, not how they read together (owner check 17-38)"

duration: 11min
completed: 2026-11-30
status: complete
---

# Phase 17 Plan 37: The KiCad way documented in the User Guide, CLAUDE.md, README and the UI-SPEC Summary

**Every documentation surface now says that a library of KiCad's add-on list is installed, updated and removed in KiCad's add-on folder and recorded in KiCad's list of installed add-ons, so KiCad's manager sees it, with the KiCad-way pages, statuses, refusals, the read-only KiCad add-ons group and the startup check described in the texts as coded; the D-33 "never touched" claims, the program/other-site/packed-file reasons and the clone of a listed library are gone.**

## Performance

- **Duration:** about 11 min
- **Started:** 2026-11-30T17:19:44Z
- **Completed:** 2026-11-30T17:30:40Z
- **Tasks:** 3 (1 tracer, 2 auto; each a test commit then a docs commit)
- **Files modified:** 6

## Accomplishments

- Tracer (Task 1, D-45): the one claim reached the User Guide ("What the catalog is"), CLAUDE.md (the ThirdParty bullet) and README (Libraries and licences), pinned by `test_catalog_page_says_where_kicads_list_installs` and `test_docs_install_kicads_list_the_kicad_way`. The tracer gate re-ran its automated verify (113 passed) before expanding.
- Task 2: the catalog page was rewritten (sections and changes below) and the Library Tree page gained the KiCad add-ons paragraph.
- Task 3: CLAUDE.md's Library Catalog... bullets, Running the GUI and Repository Structure; README; the UI-SPEC addendum.

### User Guide (`help_dialog.py`)

- Catalog sections now: What the catalog is, Adding a library, Adding by web address, **Libraries from KiCad's add-on list** (new), If a library cannot be added yet, Licences, Updating, Removing, If a library shows a problem, Update checks, Path variables. Section keys of the other sections are unchanged.
- What the catalog is: the app's own list is Würth Elektronik; SparkFun and most others come from KiCad's list; the KiCad-way claim; the statuses gain Problem: second copy and Installed in KiCad; the Size column shows the install size KiCad's list gives for its rows; KiCad's list needs no Git.
- Adding a library: the git Add kept (example `Checking Würth Elektronik... 38% ...`); a pointer to the KiCad way (KiCad's version, Names in KiCad, KiCad adds the libraries the next time it starts).
- Adding by web address: a repository on KiCad's list points you to its row (D-44); the `PCM_` names rule (D-34) now lives here, with `PCM_Espressif` and KiCad's own entry kept by Generate Tables.
- Libraries from KiCad's add-on list: KiCad's add-on folder and list of installed add-ons, both sides manage it, carry on with KiCad's manager, already installed ones show Installed, newest KiCad only; Close KiCad first (checked at the start and before the write, a failed check refuses too), the backup; the licence page, version and testing version, the check value, the package preview; no table rows, KiCad adds them at its next start per its add-on settings, Names in KiCad; Update and Remove, pinned, Installed in KiCad; the KiCad add-ons group.
- If a library cannot be added yet: KiCad's reasons (no version, newer KiCad, no version for the KiCad or system, no safe address or check value, KiCad's settings were not found).
- Updating / Removing / Update checks / Path variables: the KiCad-way update (set aside, put in place, record, delete last, cannot be stopped), remove (Libraries that leave KiCad, KiCad drops the rows at its next start unless the setting keeps them, the entry is kept on failure), the startup check of KiCad's list and the joint menu count, no path variable for KiCad's list.
- If a library shows a problem: Problem: second copy with Remove This Library, then add from its own row.
- Library Tree: the KiCad add-ons group (no tick box, footprint links and 3D models checked, one log line per add-on and kind, Generate Tables writes no row and keeps KiCad's); the source example is WurthElektronik only.

### CLAUDE.md, README, UI-SPEC

- CLAUDE.md: the list bullet (Würth curated, the new statuses, the Size rule next to the size-on-disk rule), the ThirdParty bullet with the KiCad-way claim, Add (pointer refusal text), Update/Remove/Reinstall (second copy Remove only), the follow-up after a KiCad-way job, Git (KiCad-way buttons never wait for Git), the add-on list bullet (listing rows keyed by identifier), a new bullet "KiCad's add-on list the KiCad way (D-38 to D-49)" with sub-bullets for Add, Details, Update and Remove, the Names (D-34) bullet limited to Add by URL, the progress example on Würth, the refreshing overlay for ThirdParty jobs, the update check with KiCad's list, a new "KiCad add-ons group" bullet; Running the GUI names `documents/`; Repository Structure names `kicad_pcm.py`, `pcm_download.py`, `pcm_zip.py`, `pcm_ops.py`. No workstation path (placeholders `<3rdparty>`, `<Documents>/KiCad/<version>/3rdparty`).
- README: Libraries and licences in plain words (KiCad's add-on folder, KiCad closed, backup, KiCad adds the libraries at its next start, pinned, startup check, KiCad add-ons group, second copy, Add by URL pointer, plugins and themes left to KiCad); the scratch paragraph names the `documents` folder.
- 17-UI-SPEC.md: "Addendum 2026-11-30: KiCad-list libraries the KiCad way (D-38 to D-49)" with status cells, Cannot be added yet reasons, Details rows (Size: "the install size KiCad's list gives, not measured on disk"), licence page, job strip, package preview, update and remove pages, Add by URL pointer, main window texts, and 18 UI Considerations rows (16 covered, 2 backstop); the D-33 "Add from KiCad's list" section and its CAT-10 sentence carry a superseded note; the User Guide surfaces list records the 17-37 extension.

### Doc tests renamed or added

- tests/test_help_dialog.py: `test_catalog_page_says_what_the_catalog_leaves_alone` -> `test_catalog_page_says_where_kicads_list_installs`; added `test_catalog_page_explains_kicads_way`, `test_main_window_page_names_the_add_ons_group`; `CATALOG_SECTIONS` gains the new section; `test_catalog_page_explains_cannot_be_added_yet` pins KiCad's reasons and refuses the D-33 ones; `test_catalog_page_explains_the_names` pins the `PCM_` rule under Adding by web address; `test_catalog_page_problems_and_path_variables` adds the second copy, the URL pointer and no path variable; `test_help_library_tree_names_catalog_sources` now expects WurthElektronik.
- tests/test_docs_split.py: `test_docs_name_kicads_add_on_list_and_keep_its_manager_untouched` -> `test_docs_name_kicads_add_on_list` (D-33/D-34 pins dropped, the KiCad-way tokens added); added `test_docs_install_kicads_list_the_kicad_way`; the scratch-switch test pins `documents` in Running the GUI and README.

## Task Commits

1. **Task 1 (tracer): the claim in every surface** - `365894b` (test, RED), `d9c48b7` (docs, GREEN)
2. **Task 2: the User Guide pages** - `1dc4199` (test, RED), `5903f8b` (docs, GREEN)
3. **Task 3: CLAUDE.md, README, UI-SPEC** - `69522f4` (test, RED), `28d545f` (docs, GREEN), `3482be4` (docs: Repository Structure)

**Plan metadata:** the docs commit that holds this file, then the STATE and ROADMAP commit.

## Files Created/Modified

- `kicad_lib_manager/widgets/help_dialog.py` - catalog page rewritten, Library Tree paragraph (CRLF kept)
- `CLAUDE.md` - Library Catalog... bullets, KiCad add-ons group, Running the GUI, Repository Structure (CRLF kept)
- `README.md` - Libraries and licences, the scratch paragraph (CRLF kept)
- `.planning/phases/17-library-catalog/17-UI-SPEC.md` - the addendum and the superseded notes
- `tests/test_help_dialog.py`, `tests/test_docs_split.py` - the doc tests above (CRLF kept)

## Decisions Made

See `key-decisions` above.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical] CLAUDE.md's Repository Structure named none of the KiCad-way modules**
- **Found during:** Task 3
- **Issue:** the developer guide listed the catalog's modules but not `kicad_pcm.py`, `pcm_download.py`, `pcm_zip.py` and `pcm_ops.py` (plans 17-28 to 17-33).
- **Fix:** one clause added to the `catalog/` line.
- **Committed in:** 3482be4

**2. [Rule 2 - Missing critical] The Library Tree page used SparkFun as a catalog source example**
- **Found during:** Task 2
- **Issue:** SparkFun now comes from KiCad's list and shows in the KiCad add-ons group, not as a ThirdParty source; `test_help_library_tree_names_catalog_sources` pinned the old example.
- **Fix:** the example is WurthElektronik, the test expects it.
- **Committed in:** 1dc4199, 5903f8b

### Notes

- The orchestrator's five doc items are covered: `documents/` under `--scratch-root` (CLAUDE.md and README); the curated list is Würth only (help and CLAUDE.md); the read-only KiCad add-ons group (CLAUDE.md and the Library Tree page); the superseded D-33/D-34 statements replaced with the KiCad way (manager sees it, KiCad closed, the record backed up, KiCad adds the rows at its next start, pinned never updated, second copy with Remove only, Add by URL pointer, startup check); CLAUDE.md carries no workstation path (CLAUDE.local.md untouched).
- **The quick parallel run** (Task 3 acceptance) is left to the orchestrator's post-wave gate, as instructed. The plan's automated commands pass (115 tests in `tests/test_help_dialog.py` and `tests/test_docs_split.py`), as do `tests/test_third_party_sources.py`, `tests/test_scan_cache.py` and `tests/test_custom_literals.py` (165 passed), which read `help_dialog.py`. `scripts/prepublish_scan.py --tree` is clean (579 files), and every commit was scanned before it was made.
- Requirements CAT-01, CAT-09 and CAT-10 are not flipped to complete: plan 17-38 (the owner check) still declares them.

**Total deviations:** 2 auto-fixed (Rule 2). **Impact:** documentation completeness; no scope creep.

## Issues Encountered

None. The CRLF files were edited with the Edit tool or with scripts that write CRLF back; line counts and CR counts were compared after each edit.

## Known Stubs

None.

## Threat Flags

None. T-17-110: placeholders only, the workstation-path doc test and the pre-publish scan before every commit; T-17-111: the two old sentences have negative gates and the new claim is pinned in every surface.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

17-38 (the owner check) can read the User Guide's "Libraries from KiCad's add-on list" section and the CLAUDE.md bullets as the description of what to check live: an add, update and remove of a real library of KiCad's list with KiCad closed, KiCad picking the libraries up at its next start, the startup line, the KiCad add-ons group, and how the rewritten guide page reads (D6).

## TDD Gate Compliance

Each task has a `test(17-37)` commit followed by a docs commit (the GREEN of a documentation plan is a `docs(17-37)` commit, not `feat`). RED evidence (run with `-n 0`): Task 1 failed on `AssertionError: KiCad's add-on folder` (the guide) and `GUI Behavior is missing 'installed_packages.json'` (CLAUDE.md); Task 2 failed in 7 tests on the planned claims (`Problem: second copy`, `no version`, `the next time it starts`, `KiCad add-ons`, the section list and outline count, and the missing section); Task 3 failed on `GUI Behavior is missing 'Libraries that leave KiCad'` and `Running the GUI is missing 'documents'`. All on the planned assertions, none on a fixture or import fault.

## Self-Check: PASSED

- Modified files exist; commits `365894b`, `d9c48b7`, `1dc4199`, `5903f8b`, `69522f4`, `28d545f`, `3482be4` are ancestors of HEAD on `main`
- Acceptance greps: "KiCad's own Plugin and Content Manager is never touched" in CLAUDE.md (0), "Plugin and Content Manager is left alone" in README.md (0), `def test_docs_install_kicads_list_the_kicad_way` (1), `<h3>Libraries from KiCad's add-on list</h3>` (1), `def test_catalog_page_explains_kicads_way` (1), `installed_packages.json` in CLAUDE.md (3), "KiCad-list libraries the KiCad way" in the UI-SPEC (2), "install size" in CLAUDE.md (2), "not measured on disk" in the UI-SPEC (3), `def test_docs_name_kicads_add_on_list(` (1)
- The automated commands pass; the pre-publish scan of the tree is clean; the quick parallel run is left to the orchestrator

---
*Phase: 17-library-catalog*
*Completed: 2026-11-30*
