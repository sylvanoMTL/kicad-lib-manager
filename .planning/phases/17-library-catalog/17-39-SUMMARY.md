---
phase: 17-library-catalog
plan: 39
subsystem: ui
tags: [library-catalog, kicad-way, layout, message-area, geometry, owner-check, d-38, d-40, d-43, d-44, d-46, cat-01]

requires:
  - phase: 17-library-catalog
    provides: the KiCad-way install, update and remove (17-28 to 17-36), their docs (17-37) and the owner's 12 findings (17-38)
provides:
  - MessageArea and BottomBar (catalog_pages): one message area above right-aligned buttons, fixed under every page of the detail pane
  - DataGrid: the data rows of every page as one compact grid (ROW_SPACING)
  - the package preview as the owner's mockup (summary line, what | where, Names in KiCad, Same names, Left out)
  - the result rule (a job's result leaves when its row moves on, another row is selected or the window closes)
  - pin_glyph_shown / PIN_GLYPH / PINNED_TEXT; KICAD_GONE_TEXT / KICAD_GONE_STRIP; KICAD_UPDATES_UNKNOWN_TEXT; ADDON_REFRESH_TEXT and set_addon_refresh
  - pcm_ops.drop_empty_staging; Staged.left_out; pcm_zip Extracted.ignored; KicadView.unknown_updates; ops.ON_KICAD_LIST_INSTALLED_TEXT and check_repository(installed=)
  - the KiCad-way follow-up without a hold; the typed Destination kept
affects: [phase-17-owner-recheck, phase-17-review, phase-17-verification]

actuals:
  tokens: 67000
  tasks: 3
  commits: 7
plan_head_before: 1f23ea51ac1818374f323f5488aa7320872707ad
plan_head_after: e7b7111cfb6f5fac1566434d9950cd4de3c38f3c

tech-stack:
  added: []
  patterns:
    - "Rule A: a page = its own data scroll (page_scroll, minimum one control) + a BottomBar (line, MessageArea, button row); messages go through page.show_message((text, level) lines), newest wins"
    - "Rule B: every page's bar buttons are checked whole, inside the window and outside any QScrollArea at 760 x 520 and 900 x 580"
    - "A job's result carries the state it expects its row to reach (show_result(..., expect=State.X))"
    - "drop_empty_staging runs after every pcm_ops job that may leave the app's staging folder empty (a decorator on stage_install, apply_install, apply_update, apply_remove, discard; a call in clean_staging)"

key-files:
  created:
    - .planning/phases/17-library-catalog/17-39-SUMMARY.md
  modified:
    - kicad_lib_manager/widgets/catalog_pages.py
    - kicad_lib_manager/widgets/catalog_dialog.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/catalog/pcm_ops.py
    - kicad_lib_manager/catalog/pcm_zip.py
    - kicad_lib_manager/catalog/kicad_pcm.py
    - kicad_lib_manager/catalog/ops.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - .planning/phases/17-library-catalog/17-UI-SPEC.md
    - tests/test_catalog_dialog_geometry.py
    - tests/test_catalog_pages.py
    - tests/test_catalog_dialog.py
    - tests/test_catalog_dialog_kicad.py
    - tests/test_catalog_dialog_add.py
    - tests/test_catalog_dialog_update.py
    - tests/test_pcm_ops.py
    - tests/test_pcm_zip.py
    - tests/test_pcm_download.py
    - tests/test_kicad_pcm.py
    - tests/test_catalog_ops.py
    - tests/test_main_window_addons.py
    - tests/test_main_window.py
    - tests/test_help_dialog.py

key-decisions:
  - "Rule A messages per page: the licence page's refusals (error) and the git KiCad-open line (warning); the git Add preview's Downloaded and checked line (success) and KiCad-open line (warning); a refused download as an error line plus Nothing was added as an info line; Update show_current (success), show_dirty's refusal and show_refusal (error); Remove refusals (error), the git KiCad-open line and the KiCad-way keep-closed line (warning); show_notice replaces the whole message with one error line. Row qualifiers stay in their row's value cell"
  - "The header sentence stays one line while the collection path keeps 160 px beside it, else it wraps to about half its width; on Windows (Segoe UI 9 pt, 437 px) it is one line even at the 760 px minimum, while the offscreen test font (no glyphs, 1020 px) wraps it, so two geometry tests discount the header's extra line"
  - "Short of room the splitter gives the list its 120 px and the pane the rest (before: a proportional split under 320 px), so the bottom bar keeps its room"
  - "Pin: on this workstation both Segoe UI Emoji and Segoe UI Symbol draw U+1F4CC (probe with the windows platform), so the cell reads '📌 Installed, pinned'; the offscreen test platform has no font with the glyph and reads the plain text, which is why the tests patch pin_glyph_shown"
  - "Finding 12: in the offscreen fixture Rescan itself (button and action, with and without Enter) kept a typed Destination, and the completer did not complete it to a longer entry; the only path that reproduced the loss was _on_dest_existence (the background check of the box's entries after a folder switch), which reset the box to its first entry. Fix: that check keeps a typed folder, and a typed folder that is none of the entries becomes the box's current entry when editing ends (display only, never written to the history)"
  - "Finding 9: Reinstall is never offered for a library of KiCad's list; the KiCad-way reinstall branch of the window is gone (pcm_ops keeps its reinstall planning and tests)"
  - "A result with an expected state stays while the row's state is the one it had at the result or the expected one (settled from then on); any other state, or a change after it settled, drops it"

patterns-established:
  - "Page messages: ReviewPage.show_message/clear_message and message_area(); the window's message_area() returns the area of the page shown"
  - "Data rows: ReviewPage._data_grid() -> DataGrid.add_row(title, value) / add_under(widget)"

requirements-completed: [CAT-01]

coverage:
  - id: D1
    description: "Rule A and Rule B: every page of the detail pane has a fixed bottom bar (line, one message area, right-aligned buttons) outside its scroll; every visible bar button is whole, inside the window and outside any scroll at 760 x 520 and 900 x 580"
    requirement: CAT-01
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_geometry.py#test_details_bottom_bar_stays_in_view"
        status: pass
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_geometry.py#test_every_page_keeps_its_bottom_bar_in_view"
        status: pass
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_geometry.py#test_tall_details_scroll_inside_the_pane"
        status: pass
    human_judgment: true
    rationale: "The owner re-check looks at the pages on the real 1080p screen at 175 % (the tests use the offscreen font)"
  - id: D2
    description: "Every refusal, error, page warning and step result in the page's message area, never in its data (findings 2, 3)"
    requirement: CAT-01
    verification:
      - kind: unit
        ref: "tests/test_catalog_pages.py#test_licence_page_messages_sit_in_the_message_area"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_pages.py#test_add_preview_messages_sit_in_the_message_area"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_pages.py#test_update_and_remove_messages_sit_in_the_message_area"
        status: pass
    human_judgment: false
  - id: D3
    description: "The data rows of a page are one compact grid (finding 1)"
    requirement: CAT-01
    verification:
      - kind: automated_ui
        ref: "tests/test_catalog_dialog_geometry.py#test_data_rows_are_one_compact_grid"
        status: pass
    human_judgment: false
  - id: D4
    description: "No hold after a KiCad-way job; a busy line with a waiting bar while the main window reads its add-ons group (finding 4)"
    requirement: CAT-01
    verification:
      - kind: integration
        ref: "tests/test_main_window_addons.py#test_kicad_way_job_does_not_hold_the_window"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_addons.py#test_kicad_way_job_re_reads_the_group"
        status: pass
    human_judgment: true
    rationale: "The owner re-check watches the busy line after a SparkFun-sized job"
  - id: D5
    description: "The pin on a pinned package (finding 5)"
    requirement: CAT-01
    verification:
      - kind: unit
        ref: "tests/test_catalog_dialog_kicad.py#test_pinned_row_shows_the_pin"
        status: pass
    human_judgment: true
    rationale: "Whether the pin is drawn by Windows' font fallback in the real list is seen only on the owner's screen"
  - id: D6
    description: "A job's result does not outlive its row (finding 6)"
    requirement: CAT-01
    verification:
      - kind: integration
        ref: "tests/test_catalog_dialog_kicad.py#test_result_does_not_outlive_its_row"
        status: pass
      - kind: integration
        ref: "tests/test_catalog_dialog_kicad.py#test_update_result_goes_when_the_row_moves_on"
        status: pass
    human_judgment: false
  - id: D7
    description: "The header names where each kind of library goes (finding 7)"
    requirement: CAT-01
    verification:
      - kind: unit
        ref: "tests/test_catalog_dialog.py#test_header_path_is_elided_mono_with_tooltip"
        status: pass
    human_judgment: false
  - id: D8
    description: "No empty staging folder left in KiCad's add-on folder; nothing else deleted there, never through a link or junction (finding 8)"
    requirement: CAT-01
    verification:
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_staging_folder_is_dropped_when_empty"
        status: pass
      - kind: integration
        ref: "tests/test_catalog_dialog_kicad.py#test_no_empty_staging_folder_is_left"
        status: pass
    human_judgment: false
  - id: D9
    description: "A KiCad-way record without folders reads Folders gone with its own message and Remove only (finding 9)"
    requirement: CAT-01
    verification:
      - kind: integration
        ref: "tests/test_catalog_dialog_kicad.py#test_record_without_folders"
        status: pass
    human_judgment: false
  - id: D10
    description: "Wordings: unknown installed version, the KiCad-open refusal without a process name, Add by URL of an installed listed library (finding 10)"
    requirement: CAT-01
    verification:
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_view_marks_an_unknown_installed_version"
        status: pass
      - kind: integration
        ref: "tests/test_catalog_dialog_kicad.py#test_unknown_installed_version_is_not_up_to_date"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_kicad_open_refusal_names_no_process"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_ops.py#test_add_by_url_of_an_installed_listed_repository_points_to_its_row"
        status: pass
      - kind: integration
        ref: "tests/test_catalog_dialog_kicad.py#test_url_page_points_at_the_row"
        status: pass
    human_judgment: false
  - id: D11
    description: "The package preview as the owner's mockup (finding 11)"
    requirement: CAT-01
    verification:
      - kind: integration
        ref: "tests/test_catalog_dialog_kicad.py#test_package_preview_reads_like_the_mockup"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_zip.py#test_only_library_folders_are_unpacked"
        status: pass
    human_judgment: true
    rationale: "The owner approved the mockup; the re-check compares the built page with it"
  - id: D12
    description: "A typed Destination survives Rescan (finding 12)"
    verification:
      - kind: integration
        ref: "tests/test_main_window.py#test_typed_destination_survives_rescan"
        status: pass
    human_judgment: false
  - id: D13
    description: "User Guide, CLAUDE.md and the UI-SPEC addendum describe the layout and the new texts"
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_catalog_page_explains_the_page_layout_and_the_states_of_17_39"
        status: pass
    human_judgment: true
    rationale: "Plain-language reading of the guide and CLAUDE.md is a human judgment"

duration: 60min
completed: 2026-11-30
status: complete
---

# Phase 17 Plan 39: the catalog layout and wording fixes from the owner check Summary

**Every page of the catalog's detail pane now ends in a fixed bar (a line, one message area, right-aligned buttons) that stays whole at 760 x 520 and 900 x 580, the data rows are one compact grid, the package preview reads as the owner's mockup, and the twelve findings of 17-38 each have a passing test: no hold after a KiCad-way job (a busy line instead), the pin, stale results, the header, the empty staging folder, Folders gone, three wordings and the typed Destination.**

## Performance

- **Duration:** about 60 min
- **Started:** 2026-11-30T20:06:24Z
- **Completed:** 2026-11-30T21:06Z
- **Tasks:** 3 (tracer + 2), each test-first
- **Files modified:** 24 (+ this SUMMARY)

## Accomplishments

- `MessageArea` (levels error/warning/success/info, a muted note, a busy line with an indeterminate bar; at most 4 lines tall, then it scrolls) and `BottomBar` (1 px line, the area, right-aligned buttons) in `catalog_pages.py`; `ReviewPage`, the Details page and the empty page are built on them; the pane-level scroll is gone and each page scrolls its own data.
- `DataGrid` holds every page's data rows (label column 120 px, `ROW_SPACING` = 4 px); the licence link, its note and the tick sit in the value column under Licence; `KICAD_FOLDER_NOTE` under Will be installed in.
- The package preview: muted `Version 1.0 · Licence CC BY 4.0 · about 1 MB`, What will be added as what | where (`1 symbol library`, `1 footprint library`, `3D models`, `Icon for KiCad`, `KiCad's record` with `KICAD_RECORD_TEXT` as tooltip), then Names in KiCad (KiCad's names; `NAMES_KICAD_TEXT` as tooltip), Same names (`✓ None` or the clash list) and Left out (`metadata.json (KiCad does not read it)`, muted); message `✓ Downloaded and checked. Keep KiCad closed until this ends.` The KiCad-way update preview has the same Left out row and message.
- Header: `Libraries from KiCad's add-on list go into KiCad's add-on folder; the others go into ` + the elided `{collection}/ThirdParty`.
- Pin: `📌 Installed, pinned` in the Status cell (plain `Installed, pinned` without a font that draws it) and `📌 Pinned in KiCad, ...` in the Updates row.
- Results: `show_result(..., expect=State.X)` from every job; a result leaves when the row's state moves on, another row is selected or the window closes.
- After a KiCad-way job the catalog window is never put into its finishing state: `set_addon_refresh(True)` shows `Refreshing the KiCad add-ons list in the main window...` with a waiting bar in every page's message area until the add-ons group read answers or fails.
- `pcm_ops.drop_empty_staging` (os.rmdir only, never a link or junction, every OSError ignored) after every stage, apply, discard and clean.
- Folders gone: `⚠ Folders gone` (amber, the message as tooltip), its own warning message, Folder/Libraries/Installed version/Updates hidden, Remove This Library only (refused while KiCad runs); no KiCad-way Reinstall.
- `KicadView.unknown_updates` and `KICAD_UPDATES_UNKNOWN_TEXT`; the KiCad-open refusal `KiCad is open. Close KiCad, then try again: ...` without a process name; Add by URL of an installed listed library says it is installed and points to its row.
- The User Guide's catalog page, CLAUDE.md's Library Catalog bullets and `17-UI-SPEC.md` "Addendum 2026-11-30 (17-39): page layout contract (owner-approved)".

## Findings table (for the owner re-check)

| # | Finding (17-38) | Closed by | Test |
|---|-----------------|-----------|------|
| 1 | Fact rows too far apart | one DataGrid per run of rows, `ROW_SPACING` | `test_catalog_dialog_geometry.py::test_data_rows_are_one_compact_grid` |
| 2 | Buttons scroll away | BottomBar outside the page's scroll on every page | `test_details_bottom_bar_stays_in_view`, `test_every_page_keeps_its_bottom_bar_in_view` |
| 3 | Messages move between pages | one MessageArea above the buttons; every page message goes there | `test_catalog_pages.py::test_*_messages_sit_in_the_message_area` |
| 4 | Window greys out after a KiCad-way job | no finishing hold; busy line + indeterminate bar | `test_main_window_addons.py::test_kicad_way_job_does_not_hold_the_window` |
| 5 | Pin for a pinned package | `PIN_GLYPH` when a font draws it | `test_catalog_dialog_kicad.py::test_pinned_row_shows_the_pin` |
| 6 | Old result strip stays | result rule with the expected state; close drops it | `test_result_does_not_outlive_its_row`, `test_update_result_goes_when_the_row_moves_on` |
| 7 | Header wrong for KiCad's list | new `INSTALLED_IN_TEXT` | `test_catalog_dialog.py::test_header_path_is_elided_mono_with_tooltip` |
| 8 | Empty staging folder left | `drop_empty_staging` | `test_pcm_ops.py::test_staging_folder_is_dropped_when_empty`, `test_no_empty_staging_folder_is_left` |
| 9 | Folder missing wording for a KiCad record | `⚠ Folders gone`, Remove only | `test_catalog_dialog_kicad.py::test_record_without_folders` |
| 10 | Wordings (unknown version, process name, URL pointer) | `unknown_updates`, new `KICAD_RUNNING_TEXT`, `ON_KICAD_LIST_INSTALLED_TEXT` | `test_view_marks_an_unknown_installed_version`, `test_unknown_installed_version_is_not_up_to_date`, `test_kicad_open_refusal_names_no_process`, `test_add_by_url_of_an_installed_listed_repository_points_to_its_row`, `test_url_page_points_at_the_row` |
| 11 | Add preview reads loose; metadata.json amber | the mockup layout; muted Left out row | `test_package_preview_reads_like_the_mockup`, `test_pcm_zip.py::test_only_library_folders_are_unpacked` |
| 12 | Typed Destination lost on Rescan | `_on_dest_existence` keeps a typed folder; `_keep_typed_destination` | `test_main_window.py::test_typed_destination_survives_rescan` |

**Which path lost the typed Destination (finding 12):** in the offscreen fixture (fake scan) Rescan itself, through the button and the action, with and without Enter, kept the typed folder, and the box's completer did not complete it to a longer entry. The only path that reproduced the loss was `_on_dest_existence`, the background check of the box's entries (started after a folder switch), which reset the box to its first entry whenever another entry was reported gone. A real-scan path (the Loading Libraries window taking focus) was not reproducible offscreen; the new `_keep_typed_destination` (a typed folder becomes the box's current entry when editing ends) covers any later refill too.

## Task Commits

1. **Task 1 (tracer): the Details page on a fixed bottom bar** - `6978461` (test, RED: the buttons sat inside the pane's scroll), `52a6e6a` (feat)
2. **Task 2: every page on the bar, compact rows, package preview, header, pin, stale results** - `75ebb84` (test, RED), `6dd56e8` (feat)
3. **Task 3: no hold, staging, Folders gone, wordings, Destination, docs** - `135eade` (test, RED), `dd090d9` (feat), `e7b7111` (docs)

The tracer gate: auto mode off, human_verify_mode end-of-phase and an automated-only verify, so the tracer's verify was re-run (236 passed) before the expansion tasks.

## TDD record

- RED Task 1: `test_details_bottom_bar_stays_in_view` failed on `AssertionError: Remove This Library sits in a scroll area` (and Generate Tables for the tall result) - the planned assertion, on the old layout.
- RED Task 2: the page tests failed on the planned assertions (refusals not in the message area, `Repository is not a row of a grid`, the old header text, the old result kept at Update available); `Extracted.ignored`, `Staged.left_out` and `pin_glyph_shown` were missing (AttributeError on the new fields).
- RED Task 3: `test_typed_destination_survives_rescan` failed on the existence check (`...\repo` instead of `...\project-0`); the staging tests found the empty folder; the refusal text named `(kicad, pcbnew)`; the busy-line and Folders gone tests timed out or failed on the old cells.
- GREEN: each `feat(17-39)` commit made its task's modules pass.

## Files Created/Modified

- `kicad_lib_manager/widgets/catalog_pages.py` - MessageArea, BottomBar, DataGrid, page_scroll; every page's messages; the package preview
- `kicad_lib_manager/widgets/catalog_dialog.py` - Details and empty page on the bar, message_area(), result rule, header, pin, Folders gone, unknown version, set_addon_refresh, splitter rule
- `kicad_lib_manager/main_window.py` - KiCad-way follow-up without a hold; the typed Destination kept
- `kicad_lib_manager/catalog/pcm_ops.py` - drop_empty_staging, Staged.left_out, the refusal text
- `kicad_lib_manager/catalog/pcm_zip.py` - Extracted.ignored
- `kicad_lib_manager/catalog/kicad_pcm.py` - KicadView.unknown_updates
- `kicad_lib_manager/catalog/ops.py` - ON_KICAD_LIST_INSTALLED_TEXT, check_repository(installed=)
- `kicad_lib_manager/widgets/help_dialog.py`, `CLAUDE.md`, `17-UI-SPEC.md` - the docs
- tests: the 14 modules listed in key-files

## Decisions Made

See key-decisions above (message levels per page, the header wrap rule, the splitter rule, the pin on this workstation, the Destination cause, no KiCad-way Reinstall, the result rule).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The header sentence can be wider than the row**
- **Found during:** Task 2
- **Issue:** the new sentence is 437 px in Segoe UI 9 pt, but 1020 px in the offscreen test font (no glyphs), so it squeezed the path to nothing in the tests.
- **Fix:** `_fit_header` keeps it one line while the path keeps `HEADER_PATH_MINIMUM` (160 px) beside it, else it wraps at about half its width; the header test checks "never cut" (one line wide enough, or a wrapped label as tall as it needs) and that a window wide enough keeps one line; `test_list_and_pane_keep_their_minimums` and `test_all_strips_at_minimum_height` give up exactly the header's extra line height (0 on Windows).
- **Files modified:** catalog_dialog.py, test_catalog_dialog.py, test_catalog_dialog_geometry.py
- **Committed in:** 6dd56e8

**2. [Rule 1 - Bug] The pane kept less than its bar needed in a short window**
- **Found during:** Task 1 and 2
- **Issue:** under 320 px of splitter the split was proportional (pane 55 %), and an explicit minimum height of 0 on the empty page's scroll counted as "unset" (the scroll's 67 px hint squeezed the bar).
- **Fix:** `_fit_detail` sets the pane's minimum (margins + the shown bar + one control); short of room the list keeps 120 px and the pane takes the rest; the empty page's scroll has a 1 px minimum.
- **Files modified:** catalog_dialog.py
- **Committed in:** 52a6e6a, 6dd56e8

**3. [Rule 3 - Blocking] Tests that read the old widgets or texts**
- **Found during:** all tasks
- **Issue:** tests read the removed strips, the pane scroll, `_detail_reason`, the old refusal text with process names, the staging folder after a job, and a fake `check_repository` without `installed=`.
- **Fix:** they read `message_area()` / `_result_generate_btn` with the same texts; the staging asserts expect no folder (`test_pcm_download.py`, not in the plan's file list, needed it); the fake accepts `installed`.
- **Committed in:** the feat commits
- **Note:** `test_catalog_dialog_kicad.py`'s window-minimum backstop was folded into the geometry test as the plan says; the geometry test imports `test_catalog_dialog_kicad` for its World and flows.

---

**Total deviations:** 3 auto-fixed (2 bugs, 1 blocking). **Impact:** no scope creep; the header wrap is only seen with fonts much wider than Segoe UI.

## Issues Encountered

- A stream edit flipped `tests/test_main_window.py` to LF during the Destination probe; it was converted back to CRLF before any commit (`file` reports CRLF for all five CRLF files).
- The offscreen platform has no fonts, so the screenshots were rendered offscreen with `QT_QPA_FONTDIR` set to the Windows fonts folder and Segoe UI 9 pt (screenshot run only, never the tests).
- The quick parallel run is left to the orchestrator's post-wave gate; the plan's three verify commands and all catalog, pcm and main-window modules pass with `-n 0` (1779 passed in the broad run).

## Screenshots for the owner (scratchpad, not in the repo)

Rendered offscreen at 760 x 520 with made-up data: `1_details_update_available.png`, `2_step1_refused_kicad_open.png`, `3_add_preview.png`, `4_busy_refreshing.png`, `5_list_pinned_row.png` in the session scratchpad folder `p17_39_shots`.

## User Setup Required

None.

## Next Phase Readiness

- Ready for the owner re-check of 17-38's steps on the scratch rehearsal: the pages at 1080p (175 %), the pin as drawn by Windows, the busy line after a SparkFun-sized job.
- No blocker.

## Self-Check: PASSED

- Files: catalog_pages.py, catalog_dialog.py, pcm_ops.py, kicad_pcm.py, ops.py, pcm_zip.py, main_window.py, test_catalog_dialog_geometry.py found.
- Commits: 6978461, 52a6e6a, 75ebb84, 6dd56e8, 135eade, dd090d9, e7b7111 are ancestors of HEAD.
- Verify commands: Task 1 (236 passed), Task 2 (398 passed), Task 3 (539 passed), all with `-n 0`.

---
*Phase: 17-library-catalog*
*Completed: 2026-11-30*
