---
phase: 19-menu-regroup
verified: 2026-12-04T00:00:00Z
status: passed
score: 7/7 must-haves verified
covered_files: [".planning/phases/19-menu-regroup/19-01-PLAN.md", ".planning/phases/19-menu-regroup/19-01-SUMMARY.md", ".planning/phases/19-menu-regroup/19-02-PLAN.md", ".planning/phases/19-menu-regroup/19-02-SUMMARY.md", ".planning/phases/19-menu-regroup/19-03-PLAN.md", ".planning/phases/19-menu-regroup/19-03-SUMMARY.md", ".planning/phases/19-menu-regroup/19-04-PLAN.md", ".planning/phases/19-menu-regroup/19-04-SUMMARY.md", ".planning/phases/19-menu-regroup/19-05-PLAN.md", ".planning/phases/19-menu-regroup/19-05-SUMMARY.md", ".planning/phases/19-menu-regroup/19-06-PLAN.md", ".planning/phases/19-menu-regroup/19-06-SUMMARY.md", ".planning/phases/19-menu-regroup/19-07-PLAN.md", ".planning/phases/19-menu-regroup/19-07-SUMMARY.md", ".planning/phases/19-menu-regroup/19-08-PLAN.md", ".planning/phases/19-menu-regroup/19-08-SUMMARY.md", ".planning/phases/19-menu-regroup/19-09-PLAN.md", ".planning/phases/19-menu-regroup/19-09-SUMMARY.md", ".planning/phases/19-menu-regroup/19-10-PLAN.md", ".planning/phases/19-menu-regroup/19-10-SUMMARY.md", "CLAUDE.md", "kicad_lib_manager/kicad_setup.py", "kicad_lib_manager/library_scanner.py", "kicad_lib_manager/main_window.py", "kicad_lib_manager/widgets/help_dialog.py", "kicad_lib_manager/widgets/path_vars_dialog.py", "tests/test_menu_regroup.py"]
covered_digest: "v4:sha256:8b5d1845618a9c152f46fb9dcfa6acf6afe8fac27a245436e162822c5452ab1b"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 19: Menu Regroup Verification Report

**Phase Goal:** The menus are grouped by what they act on, File / Libraries / KiCad / Settings / Help, with every v3.0 action in its agreed place and every shortcut unchanged.
**Verified:** 2026-12-04
**Status:** passed
**Re-verification:** No, initial verification

## Goal Achievement

### Observable Truths

| #  | Truth | Status | Evidence |
| -- | ----- | ------ | -------- |
| 1  | SC1: the bar reads File / Libraries / KiCad / Settings / Help with the D-02..D-06 content and separators | VERIFIED | `MainWindow._build_menu` (main_window.py:737-897) builds the five menus; each QAction is created once and added to one menu. `tests/test_menu_regroup.py::test_menu_layout_is_the_ui_spec_layout` walks the real bar and compares it to the 27-entry LAYOUT (no leading/trailing/double separators), and `test_moved_actions_are_the_same_objects` pins that the existing `_act_*` objects moved. All pass. |
| 2  | SC2: Open / New Library Collection..., Use KiCad's Folder, Recent Library Collections, Show Library Folder in Explorer sit in Settings > Library Folder; Library Catalog in Libraries | VERIFIED | `_build_library_folder_menu` (main_window.py:899-943) holds the five items in D-05 order with the separator before Show; `_act_catalog` is added to `libraries_menu` (line 829) after a separator. The LAYOUT test covers the paths. Recent submenu is rebuilt on `aboutToShow`. |
| 3  | SC3: every shortcut unchanged, checked by a test that enumerates the menu actions against the CLAUDE.md shortcut table | VERIFIED | `test_shortcuts_are_unchanged_and_unique` pins the 11 shortcuts to menu paths and checks that Select All, Deselect All and KiCad Path Variables... carry none; `test_menu_shortcuts_match_claude_md` parses CLAUDE.md `### Menu Shortcuts` rows and compares key, action text and menu with the walked bar; `test_claude_md_menu_bar_block_is_the_layout` compares `### Menu Bar` to the walked bar. CLAUDE.md lines 103-121 hold all 11 rows. |
| 4  | SC4: the User Guide and CLAUDE.md name the new menu paths; the guide still reopens on the section last chosen | VERIFIED | CLAUDE.md names Settings > Library Folder, Libraries > Migrate/Catalog, Settings > Pin / KiCad Path Variables everywhere; grep finds no stale `File > Rescan/Migrate/Library/...` or `KiCad > Pin/Set` paths in package, README, scripts or tests/README (the remaining `File > Import Part...` is correct). `tests/test_help_dialog.py::test_section_keys_are_unchanged_by_the_menu_regroup` pins 44 section anchors and 19 keys. I also compared `help_outline()` at the pre-phase commit 99b3aeb with HEAD in a throwaway worktree: the output is byte-identical (keys, pages, anchors), so a saved last section still resolves; `test_reopened_guide_brings_the_section_heading_back` and the guide path tests pass. |
| 5  | D-09: every path-variable caller shows the one Now / After dialog; the old `Change KiCad path variables?` QMessageBox is gone | VERIFIED | `Change KiCad path variables?` survives only as `QUESTION_TITLE` in path_vars_dialog.py and in guide prose. All five callers (main_window.py lines 2146, 2479, 3734, 3805, 3852, 4320: switch, Generate/Install, catalog Add/Reinstall, Set Path Variables..., Settings item) go through `_sync_path_vars` then `_ask_path_var_changes` then `PathVarsDialog` via the single seam `_exec_path_var_dialog`. Dialog has title, bold lead, Mono folder, Variable/Now/After table (`not set`, elide-middle with full tooltip, Now normalised for non-text values per WR-06), consequence lines (catalog variant names library and folder), settings-file line, the not-needed note, Keep (default, first focus, Esc) and Change (autoDefault off). The KiCad-open Retry / Change anyway / Not now box is retained. `tests/test_path_vars_dialog.py` (13) and `tests/test_main_window_path_vars.py` (10) pass; conftest guard fails any test that really `exec`s the dialog. |
| 6  | D-10 and D-11: Settings > KiCad Path Variables... runs on demand with the Already-right variant, refusals in a dialog, rows = collection variables plus catalog libraries' variables | VERIFIED | `_on_path_vars_requested` (line 3792) refuses while a scan runs (log + `KiCad Path Variables` info dialog), is disabled with `_library_actions_busy` (line 1016), else `_sync_path_vars(requested=True)`. `_show_path_vars_already_right` reads rows without a KiCad process check or write, shows the ALREADY_RIGHT variant with only Close, always ends the step. Requested steps say every warning/error in a `KiCad Path Variables` dialog; automatic offers stay in the log unless they asked (line 3296). Rows come from `path_var_rows(... extra_vars=self._catalog_vars())`. Tests `test_path_variables_item_*` and the path-vars suites pass. |
| 7  | D-12 (owner gap G-01): Pin Atomic Libraries in KiCad... is checkable, ticked only when every Atomic_ library of the picked project is pinned; a click on the ticked item unpins (only Atomic_ pins), reusing the Pin gates | VERIFIED | `_act_setup_chooser.setCheckable(True)`, `_on_pin_item` decides from a fresh `kicad_project.resolve` read and undoes Qt's auto-toggle, `_start_pin_step(unpin=...)` and `_on_chooser_check` drive `sync_kicad_chooser(..., unpin=True)`; `plan_unpins` / `UNPIN_*` in kicad_setup.py. The tick (`_pins_all_atomic(fresh=False)`) uses the off-thread project state and does no folder probe on menu open (WR-03 fix, line 3390-3411). WR-04: `_on_chooser_check` ends in `finally`, busy flag cleared except on Retry. Behavioral tests exist and pass: `tests/test_main_window_pin_tick.py` (19) and `tests/test_kicad_setup_unpin.py` (12). Owner already confirmed the 19-10 pictures (ticked item, Unpin question). |

**Score:** 7/7 truths verified (0 present, behavior-unverified)

Behavior-dependent truths (Pin tick/Unpin transitions, step always ends, busy flag reset, Already-right step ends) each have a passing behavioral test, so none is left PRESENT_BEHAVIOR_UNVERIFIED.

### Required Artifacts

| Artifact | Expected | Status | Details |
| -------- | -------- | ------ | ------- |
| `kicad_lib_manager/main_window.py` | five-menu `_build_menu`, Library Folder submenu, path-var seam, Pin tick/Unpin | VERIFIED | Substantive and wired (read above). |
| `kicad_lib_manager/widgets/path_vars_dialog.py` | Now / After dialog, Question and Already-right variants | VERIFIED | 321 lines, imported and constructed in main_window.py (lines 3098, 3213). |
| `kicad_lib_manager/kicad_setup.py` | Unpin plan and words, plain refusals | VERIFIED | `plan_unpins`, `UNPIN_REFUSAL_TEXT`, `_UNPIN_WORDS` present; `atomic_libraries_pinned` feeds the tick. |
| `kicad_lib_manager/library_scanner.py` | plain refusal lines, `path_var_rows` helper | VERIFIED | Worktree refusal in plain words (line 140-146). |
| `kicad_lib_manager/widgets/help_dialog.py` | guide names new menus and dialog, keys stable | VERIFIED | Outline identical to pre-phase. |
| `CLAUDE.md` | Menu Bar and Menu Shortcuts blocks, behavior bullets | VERIFIED | Checked by test against the real bar. |
| `tests/test_menu_regroup.py`, `tests/menu_helpers.py`, `tests/path_var_seam.py` | menu-walking tests and shared seam | VERIFIED | 19 tests pass. |

### Key Link Verification

| From | To | Via | Status | Details |
| ---- | -- | --- | ------ | ------- |
| `_act_path_vars` | `_on_path_vars_requested` | `triggered` | WIRED | line 861 |
| `_act_setup_chooser` | `_on_pin_item` | `triggered`, checkable | WIRED | lines 874-875 |
| Settings `aboutToShow` | `_refresh_library_actions`, `_refresh_pin_tick` | signal | WIRED | lines 879-880 |
| `_refresh_tick_lock` | buttons and `_act_select_all` / `_act_deselect_all` | one list | WIRED | lines 1930-1940 |
| all callers | `PathVarsDialog` | `_sync_path_vars` then `_exec_path_var_dialog` | WIRED | one seam |
| `_act_catalog` | menu text `(n updates)` | updated in place | WIRED | `test_catalog_count_survives_the_move` |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
| -------- | ---- | ------ | --------- | ------ |
| PathVarsDialog table | rows (name, Now, After) | `sync_kicad_path_vars` `_plan_changes` / `path_var_rows` reading `kicad_common.json` | yes | FLOWING |
| PathVarsDialog catalog lines | `libraries` mapping | `catalog_names.path_var_owners(root, catalog_manifest.load(root))` | yes | FLOWING |
| Pin tick | checked state | `atomic_libraries_pinned(project folder)` reading kicad_common.json and project lists | yes | FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
| -------- | ------- | ------ | ------ |
| Phase test files | `pytest tests/test_menu_regroup.py test_path_vars_dialog.py test_main_window_path_vars.py test_main_window_pin_tick.py test_kicad_setup_unpin.py test_docs_split.py test_help_dialog.py` | 239 passed | PASS |
| Menu test serial | `pytest tests/test_menu_regroup.py -n 0` | 19 passed | PASS |
| Quick gate | `pytest -x -q --tb=short` | 6361 passed, 4 skipped (Windows symlink privilege, plus corpus deselected) in 104 s | PASS |
| Guide section keys vs pre-phase | `help_outline()` at 99b3aeb vs HEAD | identical | PASS |

### Probe Execution

SKIPPED: the phase declares no probe scripts.

### Requirements Coverage

| Requirement | Description | Status | Evidence |
| ----------- | ----------- | ------ | -------- |
| MENU-01 | Menus regrouped File / Libraries / KiCad / Settings / Help with the agreed layout | SATISFIED | Truths 1, 7; layout test |
| MENU-02 | New actions in agreed menus (Library Folder items in Settings > Library Folder, Library Catalog in Libraries, KiCad Path Variables... in Settings) | SATISFIED | Truths 2, 5, 6 |
| MENU-03 | Every shortcut unchanged; guide and CLAUDE.md paths updated | SATISFIED | Truths 3, 4 |

No orphaned requirements: REQUIREMENTS.md maps only MENU-01..03 to Phase 19.

### Anti-Patterns Found

None blocking. No TBD/FIXME/XXX markers introduced in the touched files that lack a reference (grep of the phase's code files). All ten review findings are dispositioned in 19-REVIEW.md and the fixes are present in the code: WR-01/05 (plain wording, `_StepWords`), WR-02 (Ctrl+Return text in CLAUDE.md and docstring now correct), WR-03 (`_pins_all_atomic` no probe), WR-04 (`finally`), WR-06 (`_now_text`), IN-01 (3 s give-back). IN-02 (tooltip does not change with the tick), IN-03 (tick follows pins only) and IN-04 (Unpin keeps Pin gates) are accepted owner-approved spec behaviour.

### Human Verification Required

None. The owner already passed the 19-08 pictures (menus, Library Folder submenu, Question and Already-right dialogs) and the 19-10 pictures (ticked Pin item, Unpin question).

### Advisory (non-blocking)

- The folded todo `.planning/todos/pending/2026-11-27-path-variable-question-dialog.md` is still in `pending/`; 19-CONTEXT says to move it to done when the phase completes. This is bookkeeping for the orchestrator, not a goal gap.
- ROADMAP.md line 51 (phase list) still reads "Menu Regroup - Menus regrouped into File / Libraries / KiCad / Help ... " and is unchecked; update it to the five-menu wording and mark it complete when closing the phase.

### Gaps Summary

No gaps. The five-menu layout, the placement of every v3.0 action, the unchanged shortcut set (enforced by tests against both the live menu bar and CLAUDE.md), the single Now / After dialog for every path-variable caller (including the on-demand Already-right item), the Pin tick and Unpin, and the documentation (CLAUDE.md, User Guide with unchanged section keys) are all present, wired and tested. The quick gate is green.

---

_Verified: 2026-12-04_
_Verifier: Claude (gsd-verifier)_
