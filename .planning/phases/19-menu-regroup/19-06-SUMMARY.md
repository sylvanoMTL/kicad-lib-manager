---
phase: 19-menu-regroup
plan: 06
subsystem: docs
tags: [user-guide, help-dialog, menu-paths, path-variables-dialog, section-keys, tdd]

requires:
  - phase: 19-menu-regroup
    provides: 19-03 the five-menu bar, 19-05 the Already-right variant and the status-bar line of the on-demand KiCad Path Variables item
provides:
  - the User Guide names Settings > Library Folder > ..., Settings > Set KiCad Footprint Path..., Settings > Pin Atomic Libraries in KiCad..., Settings > KiCad Path Variables..., Libraries > ... and KiCad > ... paths
  - the guide describes the Variable / Now / After dialog (Keep Current Variables default, Change Variables, KiCad settings file, Already-right variant with Close)
  - the Keyboard Shortcuts page with a paragraph on the five menus and a Menu column
  - PINNED_SECTIONS (44 pairs) and PINNED_KEYS (19 keys) in tests/test_help_dialog.py
affects: [19-07, 19-08]

actuals:
  tokens: 5000
  tasks: 2
  commits: 2
plan_head_before: 08b39eebb6afed86077a7328425f49108e91e27c
plan_head_after: 0e150b53d8cd5fbe73f9bfdcd62d48970ce8ab43

tech-stack:
  added: []
  patterns:
    - "A pinned (page, h3 anchor) list written before any guide edit, so a renamed heading fails a test instead of losing the saved last section"

key-files:
  created: []
  modified:
    - kicad_lib_manager/widgets/help_dialog.py
    - tests/test_help_dialog.py

key-decisions:
  - "Only paragraph, list and table text of the guide changed: no h3 heading, no TOC_STRUCTURE key or label (47 h3 before and after, 44 pairs and 19 keys pinned)"
  - "The guide describes the Already-right variant and the offers that come by themselves exactly as 19-05 built them: an automatic offer that cannot ask still only logs; the menu item and the catalog's Set Path Variables... say why in a dialog with the log's sentence"
  - "The status-bar line 'Checking whether KiCad is open...' is not described in the guide: it is a transient hint, and the guide stays about what the owner does"

patterns-established:
  - "Guide tests read a page's rendered text through _page_text and one h3 section through _section_text, so a claim is pinned to the section that makes it"

requirements-completed: []

coverage:
  - id: D1
    description: "The guide's section keys are unchanged: the 44 (page, h3 anchor) pairs and the 19 page and group keys of help_outline(), pinned by a test written and run green before any guide edit; 47 h3 headings before and after"
    requirement: MENU-03
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_section_keys_are_unchanged_by_the_menu_regroup"
        status: pass
    human_judgment: false
  - id: D2
    description: "With no saved section the guide opens on Overview (the guide half of the MENU-03 empty edge); the stale-place fallbacks still hold"
    requirement: MENU-03
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_guide_without_a_saved_place_opens_on_its_first_page"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_stale_saved_places_fall_back"
        status: pass
    human_judgment: false
  - id: D3
    description: "The Library Folder and KiCad Detection pages name the Settings menu paths (Open before New) and the Now / After dialog with Keep Current Variables, Change Variables, the Already-right variant and Settings > KiCad Path Variables..."
    requirement: MENU-03
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_library_folder_page_names_the_settings_menu_and_the_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_help_library_folder_page"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_kicad_detection_page_names_the_settings_item"
        status: pass
    human_judgment: false
  - id: D4
    description: "Every other page names its new menu (Libraries, KiCad, Settings); the only File path left is File > Import Part...; no page says 'in the File menu'; the catalog Path variables section describes the dialog"
    requirement: MENU-03
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_guide_names_no_old_file_menu_path"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_catalog_page_problems_and_path_variables"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_catalog_page_names_the_window_and_the_buttons"
        status: pass
    human_judgment: false
  - id: D5
    description: "The Keyboard Shortcuts page names the five menus and every row carries its menu (File, Libraries, KiCad, Settings, Help); all eleven shortcuts stay"
    requirement: MENU-03
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_help_shortcuts_complete"
        status: pass
    human_judgment: false
  - id: D6
    description: "How the rewritten guide pages read to the owner (tone, completeness of the path-variable explanation)"
    verification: []
    human_judgment: true
    rationale: "Tests assert the claims and the paths; whether the prose is clear is the owner's judgment"

duration: 25min
completed: 2026-12-04
status: complete
---

# Phase 19 Plan 06: User Guide menu paths and the Now / After dialog Summary

**The User Guide now sends the owner to the new File, Libraries, KiCad, Settings and Help menus, describes the Variable / Now / After path-variables dialog and its on-demand Already-right variant, and gives the shortcuts table a Menu column, while all 44 section keys and 19 page keys stay byte-identical.**

## Performance

- **Duration:** about 25 min
- **Completed:** 2026-12-04
- **Tasks:** 2 (1 tracer, 1 auto; both TDD)
- **Files modified:** 2

## Accomplishments

- **Pinned first:** `PINNED_SECTIONS` (44 pairs) and `PINNED_KEYS` (19 keys) were generated from `help_outline()` at 08b39ee, the test ran green before any guide edit, and the `<h3>` count is 47 before and after.
- **Library Folder page:** an opening sentence names the Settings menu and its Library Folder submenu; the five bullets read `Settings > Library Folder > Open Library Collection...`, `New Library Collection...`, `Use KiCad's Folder`, `Recent Library Collections`, `Show Library Folder in Explorer` (Open before New, explanations unchanged). The `KiCad path variables after a switch` section now says the app shows the **Change KiCad path variables?** dialog with a Variable, Now and After table, naming the KiCad settings file; **Keep Current Variables** is the default and the answer of Esc; nothing is written without **Change Variables**; an offer that comes by itself still asks nothing and only the log says so; a second paragraph describes **Settings > KiCad Path Variables...** (same dialog on request, `KiCad already uses these folders.` and Close when nothing changes, a dialog with the log's sentence when KiCad's settings cannot be read or the folder is a git worktree, the catalog's Set Path Variables... doing the same). The sentence about a switch being refused with a message box is unchanged.
- **Other pages:** KiCad Detection (`Settings > Set KiCad Footprint Path...`, Ctrl+K), Library Tree (`Libraries > Check Atomic Parts...`), Selecting (a sentence for `Libraries > Select All`, `Deselect All`, `Rescan Libraries`), Generating (`KiCad > Generate Tables`, the wrong-checkout switch path, `Settings > Pin Atomic Libraries in KiCad...`), Importing (File > Import Part... stays; the footprint note and the wrong-checkout sentence), Library Catalog (`Libraries > Library Catalog...`, the Path variables paragraph with the dialog and `Settings > KiCad Path Variables...`), Migrating, Restoring (`KiCad > Restore Backup...`).
- **Keyboard Shortcuts:** a paragraph names the five menus and what each holds; the table is Shortcut, Action, Menu with all eleven rows in menu order; the Ctrl+K row reads Set KiCad Footprint Path and the F1 row keeps its text.
- **Gates:** `File &rarr;` 13 -> 1 (only Import Part), `File menu` 1 -> 0, `Libraries &rarr;` 5, `KiCad &rarr;` 2, `<th>Menu</th>` 1, `Settings &rarr; Library Folder &rarr;` 5, `<h3>` 47, CR count equals line count in both files.

## Task Commits

1. **Task 1 (tracer): pinned section keys, Library Folder and KiCad Detection pages** - `b5b22d5` (docs)
2. **Task 2: the other pages and the Keyboard Shortcuts Menu column** - `0e150b5` (docs)

The tracer's verify (`tests/test_help_dialog.py`, `tests/test_docs_split.py`, the prepublish scan) passed end to end before the expansion task.

## TDD Gate Compliance

- **Task 1:** the two pinned-key tests passed before any guide edit (they guard an unchanged state); the three tests for the new text failed (RED) and passed after the text change. Tests and guide text are in one commit because the tracer commits the proven slice together.
- **Task 2:** four tests failed (RED: the shortcuts Menu column, the catalog page, the catalog Path variables claims, the old-File-path test) and passed after the text change, committed together. `gsd_run check tdd-red-evidence` was not run (pytest console output is not a supported report format, as in earlier plans of this phase).

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None. The quick gate `pytest -x -q` is green: 6313 passed, 4 skipped (3 Windows symlink-privilege skips and the real-KiCad-config corpus test; the budget is 10), 112 s.

## Known Stubs

None.

## Threat Flags

None. Mitigations of the plan's register: T-19-20 (the pinned lists and the h3 count), T-19-21 (the prepublish scan of both files is clean; tests/test_docs_split.py passes), T-19-22 (`test_guide_names_no_old_file_menu_path` and the `File &rarr;` count of 1).

## Next Phase Readiness

The guide is done. MENU-03 stays open in REQUIREMENTS.md because plans 19-07 and 19-08 also declare it. CLAUDE.md, README.md and the in-app sentences that name a menu path are left to 19-07 and 19-08.

## Self-Check: PASSED

- Files exist: kicad_lib_manager/widgets/help_dialog.py and tests/test_help_dialog.py (both CRLF, CR count equals line count).
- Commits exist: b5b22d5 and 0e150b5 (ancestors of HEAD).
- Acceptance greps and the automated commands of both tasks pass, then the quick run.
