---
phase: 19-menu-regroup
plan: 07
subsystem: docs
tags: [claude-md, readme, menu-paths, shortcuts, path-variables-dialog, in-app-sentences, tdd]

requires:
  - phase: 19-menu-regroup
    provides: 19-03 the five-menu bar, 19-04 the Now / After dialog for every caller, 19-05 the on-demand KiCad Path Variables item with the Already-right variant, the refusal dialogs and the status-bar line, 19-01 the plain refusal sentences and the Pin consequence
provides:
  - CLAUDE.md ### Menu Bar block and the eleven-row ### Menu Shortcuts list with each row's menu, both checked against the real menu bar by tests
  - CLAUDE.md GUI Behavior bullets that name the new menu paths and describe the Now / After dialog (Keep Current Variables default and Esc), the KiCad Path Variables... item, its Already-right variant with Close, the refusal dialogs that repeat the plain log sentence, the Pin step's consequence wording and the status-bar line
  - README.md, the two wrong-checkout sentences, the already-a-collection sentence and the collection templates naming Settings, Libraries and KiCad paths
affects: [19-08]

actuals:
  tokens: 4400
  tasks: 3
  commits: 3
plan_head_before: 3997fb6d2f9a69563564293b467bdb0289e40227
plan_head_after: 0ffc20ce4aa5b31d4bb748da0b0547ced66d4668

tech-stack:
  added: []
  patterns:
    - "A doc that lists the app's shortcuts and menu bar is parsed by a test and compared with the walked menu bar, so the two cannot drift"

key-files:
  created: []
  modified:
    - CLAUDE.md
    - README.md
    - kicad_lib_manager/kicad_setup.py
    - kicad_lib_manager/collection.py
    - scripts/catalog/collection/CLAUDE.md
    - scripts/catalog/collection/README.md
    - scripts/catalog/wurth_to_catalog.py
    - tests/test_menu_regroup.py
    - tests/test_docs_split.py
    - tests/test_checkout_check.py
    - tests/test_collection.py

key-decisions:
  - "The Now / After dialog is described once, in the Open Library Collection... bullet (rows, consequence lines, settings file, Keep Current Variables as default, first focus and the answer of Esc, close box, Enter and Ctrl+Return), with the short rule repeated in the Library folder bullet; the new KiCad Path Variables... bullet describes only what is specific to the on-demand item"
  - "The Dialogs bullet's own-answers list now reads (Retry, Keep Current Variables): the old (Retry, No) named a button that no longer exists"
  - "The Pin bullet states the consequence wording of its settings-file refusals (so the Atomic libraries were not pinned in KiCad) and says the path-variable step ends its own with so the path variables were not changed, because the two steps share one reader"
  - "The Check Atomic Parts action gets no bullet of its own (it had none): the Menu Bar block, the shortcut row and the Dialogs bullet name it"

patterns-established:
  - "The roadmap's shortcut test reads CLAUDE.md: test_menu_shortcuts_match_claude_md compares key, plain action text and menu of every shortcut action with its row"

requirements-completed: []

coverage:
  - id: D1
    description: "CLAUDE.md's ### Menu Shortcuts lists the eleven shortcuts in the agreed order, each as key, action and menu; a test compares them with the actions of the real menu bar (shortcut, text, top-level menu) and with the keys of EXPECTED_SHORTCUTS"
    requirement: MENU-03
    verification:
      - kind: unit
        ref: "tests/test_menu_regroup.py#test_menu_shortcuts_match_claude_md"
        status: pass
    human_judgment: false
  - id: D2
    description: "CLAUDE.md's ### Menu Bar block names the five menus and their items in the order of the walked menu bar, the Library Folder submenu's items in brackets"
    requirement: MENU-03
    verification:
      - kind: unit
        ref: "tests/test_menu_regroup.py#test_claude_md_menu_bar_block_is_the_layout"
        status: pass
    human_judgment: false
  - id: D3
    description: "GUI Behavior names every moved item under its new menu, describes the Now / After dialog (Keep Current Variables default and Esc, Change Variables), the KiCad Path Variables... bullet with its Already-right variant and Close, the refusal dialog repeating its log line, the Pin consequence wording and the status-bar line; no File menu place, no right under Import Part and no No is the default are left"
    requirement: MENU-02
    verification:
      - kind: unit
        ref: "tests/test_docs_split.py#test_claude_md_names_the_new_menu_paths"
        status: pass
    human_judgment: false
  - id: D4
    description: "README names Settings > Library Folder for Open and New Library Collection..., drops the Change Folder... sentence, names Libraries > Library Catalog... and describes the Now / After dialog with Keep Current Variables"
    requirement: MENU-02
    verification:
      - kind: unit
        ref: "tests/test_docs_split.py#test_readme_names_the_new_menu_paths"
        status: pass
    human_judgment: false
  - id: D5
    description: "The wrong-checkout refusal and warning say Settings > Library Folder > Use KiCad's Folder; the already-a-collection refusal says Settings > Library Folder > Open Library Collection..."
    requirement: MENU-02
    verification:
      - kind: unit
        ref: "tests/test_checkout_check.py#test_warning_text"
        status: pass
      - kind: unit
        ref: "tests/test_checkout_check.py#test_refusal_text"
        status: pass
      - kind: unit
        ref: "tests/test_collection.py#test_new_rows_target_holds_a_collection"
        status: pass
      - kind: unit
        ref: "tests/test_collection.py#test_create_twice_is_refused"
        status: pass
    human_judgment: false
  - id: D6
    description: "No tracked doc, code string or script template outside .planning and the User Guide names a moved item under its old File-menu path (repository-wide git grep exits 1, no match)"
    requirement: MENU-03
    verification:
      - kind: unit
        ref: "tests/test_docs_split.py#test_claude_md_names_the_new_menu_paths"
        status: pass
      - kind: unit
        ref: "tests/test_docs_split.py#test_readme_names_the_new_menu_paths"
        status: pass
    human_judgment: false
  - id: D7
    description: "How the new CLAUDE.md and README paragraphs read to the owner (completeness and tone of the path-variable explanation)"
    verification: []
    human_judgment: true
    rationale: "Tests pin the tokens and the paths; whether the prose is clear is the owner's judgment"

duration: 30min
completed: 2026-12-04
status: complete
---

# Phase 19 Plan 07: CLAUDE.md, README and in-app sentences name the new menu paths Summary

**CLAUDE.md now states the five-menu bar and all eleven shortcuts with their menus (both checked against the real menu bar by tests) and describes the Now / After path-variables dialog, the on-demand KiCad Path Variables... item and its refusals as 19-04 and 19-05 built them; README, the app's refusal sentences and the collection templates send the user to the new menus.**

## Performance

- **Duration:** about 30 min
- **Completed:** 2026-12-04
- **Tasks:** 3 (1 tracer, 2 auto; all TDD)
- **Files modified:** 11

## Accomplishments

- **CLAUDE.md, Menu Bar and shortcuts (Task 1):** a `### Menu Bar` block (5 bullets) above `### Menu Shortcuts`, whose seven rows became eleven, each `key — action (Menu[; note])` in the agreed order (Ctrl+I, Ctrl+Q, Ctrl+Shift+R, Ctrl+Shift+A, Ctrl+Shift+M, Ctrl+Shift+L, Ctrl+G, Ctrl+R, Ctrl+K, Ctrl+Shift+K, F1). The old `Set KiCad Path (rescans after change)` row now reads `Set KiCad Footprint Path (Settings; rescans after change)`. CLAUDE.md went from 144 to 156 lines (CRLF kept, every line).
- **CLAUDE.md, GUI Behavior (Task 2):** the Library folder bullet says switching is in Settings > Library Folder (Show Library Folder in Explorer added) and states the dialog rule (Keep Current Variables default, first focus, Esc; nothing written without Change Variables). The Open Library Collection... bullet describes the Now / After dialog `Change KiCad path variables?` for every caller: the Variable | Now | After table of the variables that would change (`KICAD_LIB_GITHUB`, `CUSTOM_3DMODEL_DIR`, one row per catalog library variable, `not set`), the consequence lines, the KiCad settings file, Keep Current Variables as default and as the answer of Esc, the close box, Enter and Ctrl+Return, window-modal over the origin. New and Open take `(Settings > Library Folder, no shortcut)`; Library Catalog... takes `(Libraries > Library Catalog..., Ctrl+Shift+L)` without the old Import Part placement; the catalog-job sentence names the same dialog and the on-request entries; Rescan says `also in the Libraries menu`; the Select All / Deselect All bullet adds the Libraries menu items with the same rules and tips (set from `_refresh_tick_lock`); Migrate, Pin, Generate Tables and Restore Backup name their menus; the Wrong checkout bullet names the full switch path.
- **The Dialogs bullet:** the own-answers list is `(Retry, Keep Current Variables)` (it said No); a step you started (the catalog's Set Path Variables... and Settings > KiCad Path Variables...) shows its refusal in one `KiCad Path Variables` dialog whose sentence is the log line word for word, and `KiCad Path Variables` also titles the Already-right dialog and the on-demand refusals.
- **The new KiCad Path Variables... bullet (after Pin):** Settings menu, no shortcut; reads the settings first and writes and backs up nothing until Change Variables; Already-right variant at once (no running-KiCad check) with `KiCad already uses these folders.`, the settings file and only Close; the status-bar line `Checking whether KiCad is open...` (which gives back the message it replaced) while the check runs, then the question listing only the changing rows or the KiCad-is-open question; the refusal dialog in plain language at its severity (warning icon for not found and worktree, error icon for unreadable and unexpected layout); disabled in every state of `_library_actions_busy`; the scan-running trigger logs `A scan is already running; request ignored.` in a `KiCad Path Variables` information dialog.
- **The Pin bullet:** states that a settings file that cannot be read is refused with the Pin step's own consequence, `so the Atomic libraries were not pinned in KiCad`, and that the shared reader gives the path-variable step `so the path variables were not changed`.
- **README (Task 3):** the path-variable sentence names the dialog, Keep Current Variables and Change Variables and the on-request Settings > KiCad Path Variables...; Open and New Library Collection... read `(Settings > Library Folder)`; the Change Folder... sentence is gone; the Use KiCad's Folder / Recent / Show sentence says they are in the same submenu; the catalog sentence reads `Libraries > Library Catalog...`.
- **In-app sentences:** `wrong_checkout_refusal` and `wrong_checkout_warning` say `Switch with Settings > Library Folder > Use KiCad's Folder` (each path on one source line, so a grep finds both); the already-a-collection refusal says `Use Settings > Library Folder > Open Library Collection... to open it.`; the two tests files that held those sentences moved with them.
- **Templates:** `scripts/catalog/collection/CLAUDE.md` (2 places) and `scripts/catalog/collection/README.md` say `Libraries > Library Catalog...`; `wurth_to_catalog.py` prints `KiCad > Restore Backup... (Ctrl+R)`; `File > Import Part...` stays in `scripts/catalog/collection/CLAUDE.md` and `scripts/split/collection/CLAUDE.md` (unchanged).
- **Repository-wide check:** `git grep` of the ten old File-menu paths over CLAUDE.md, README.md, `kicad_lib_manager` (without the guide, which 19-06 gated) and `scripts` exits 1 with no match; `File menu` and `No is the default` are 0 in CLAUDE.md and README.md.

## Task Commits

1. **Task 1 (tracer): the Menu Bar block, the eleven shortcut rows and their two tests** - `8cbbd18` (docs; the two tests failed RED against the old CLAUDE.md, passed after the text)
2. **Task 2: GUI Behavior bullets, the Now / After dialog and the on-demand item** - `3a41548` (docs; `test_claude_md_names_the_new_menu_paths` failed RED first)
3. **Task 3: README, in-app sentences, templates** - `0ffc20c` (docs; five tests failed RED first: README path test, two checkout tests, two collection tests)

The tracer's verify (`tests/test_menu_regroup.py`, `tests/test_docs_split.py`, the prepublish scan) passed end to end before the expansion tasks.

## TDD Gate Compliance

- **Task 1:** RED observed (both CLAUDE.md tests failed on the missing `### Menu Bar` heading and the old rows), GREEN after the CLAUDE.md edit; tests and text are in one commit because the tracer commits the proven slice together.
- **Task 2:** RED observed (`test_claude_md_names_the_new_menu_paths` failed on the first missing token), GREEN after the text; one commit.
- **Task 3:** RED observed (5 failures: `test_readme_names_the_new_menu_paths`, `test_warning_text`, `test_refusal_text`, `test_new_rows_target_holds_a_collection`, `test_create_twice_is_refused`), GREEN after the text and the two string edits; one commit. `gsd_run check tdd-red-evidence` was not run (pytest console output is not a supported report format, as earlier in this phase).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical functionality] The 19-04 and 19-05 SUMMARYs' open item: CLAUDE.md described the old Yes / No question**
- **Found during:** Task 2 (carried in by the orchestrator's instruction and by both SUMMARYs)
- **Issue:** the Library folder, Open Library Collection..., catalog-job and Dialogs bullets still said `No is the default; nothing is written without Yes`, `(Retry, No)` and `the existing question`; nothing described the Already-right variant, the status-bar line `Checking whether KiCad is open...`, the refusal dialogs of the on-demand step or the Pin step's consequence wording.
- **Fix:** described all of them as 19-01, 19-04 and 19-05 built them (see Accomplishments); the plan's UI-SPEC wording was checked against the code (`PathVarsDialog`, `_show_path_vars_already_right`, `_CHECKING_KICAD_TEXT`, `PIN_CONSEQUENCE`) before being written.
- **Files modified:** CLAUDE.md, tests/test_docs_split.py (the test pins the new tokens and the absence of `nothing is written without Yes`)
- **Commit:** 3a41548

**2. [Rule 1 - Bug] The plan's grep acceptance needs each path on one source line**
- **Found during:** Task 3
- **Issue:** the new wrong-checkout sentence split across two f-string lines would pass the behavior test but not `grep -c "Settings > Library Folder > Use KiCad's Folder" kicad_setup.py` (expected 2).
- **Fix:** the strings are wrapped before the path, so each path stays whole on one line.
- **Files modified:** kicad_lib_manager/kicad_setup.py
- **Commit:** 0ffc20c

**Total deviations:** 2 auto-fixed (1 missing documentation the plan did not list but the SUMMARYs and the orchestrator named, 1 line-wrap detail). **Impact:** none on behavior.

CRLF kept in CLAUDE.md, README.md, kicad_setup.py, collection.py and the three CRLF test files (byte count of CRLF equals line count); LF kept in tests/test_menu_regroup.py and the three scripts/catalog files.

## Issues Encountered

None. The quick gate `pytest -x -q` is green: 6317 passed, 4 skipped (Windows symlink-privilege skips and the real-KiCad-config corpus test; the budget is 10), 43 corpus tests deselected, 119 s. The prepublish scan was clean before each of the three commits.

## Known Stubs

None.

## Threat Flags

None. Mitigations of the plan's register: T-19-23 (the prepublish scan of every changed file before each commit; `test_docs_hold_no_workstation_path` passes), T-19-24 (`test_menu_shortcuts_match_claude_md`, `test_claude_md_menu_bar_block_is_the_layout`, the two path tests and the repository-wide git grep).

## Next Phase Readiness

Ready for 19-08. MENU-02 and MENU-03 stay open in REQUIREMENTS.md because 19-08 also declares them (and MENU-01). The `.claude/CLAUDE.md` GSD file names no menu and is unchanged.

## Self-Check: PASSED

- Files exist: CLAUDE.md, README.md, kicad_lib_manager/kicad_setup.py, kicad_lib_manager/collection.py, scripts/catalog/collection/CLAUDE.md, scripts/catalog/collection/README.md, scripts/catalog/wurth_to_catalog.py, tests/test_menu_regroup.py, tests/test_docs_split.py, tests/test_checkout_check.py, tests/test_collection.py.
- Commits exist: 8cbbd18, 3a41548 and 0ffc20c (ancestors of HEAD).
- Acceptance greps and the automated commands of the three tasks pass, then the quick run.
