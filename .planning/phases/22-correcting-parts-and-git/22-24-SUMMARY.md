---
phase: 22-correcting-parts-and-git
plan: 24
subsystem: user-guide
tags: [qt-doc-pictures, qpicture, user-guide, pyside6, docs]

requires:
  - phase: 22-correcting-parts-and-git
    provides: "object names for the windows of the phase (22-22), the guide pages and their quotes"
provides:
  - "scripts/guide: one command that draws 21 numbered guide pictures and 2 README pictures from the real windows"
  - "PictureBrowser, the guide's browser for .pic pictures, loading plain file names from resources/guide only"
  - "the guide pages Library Tree, Selecting, Library Folder, Importing Parts, Library Catalog, Git and Restoring Backups show their windows with a numbered table"
  - "tests that keep picture, control list, table and labels in agreement"
affects: [22-23, release-notes, user-guide]

actuals:
  tokens: 48000
  tasks: 4
  commits: 4
plan_head_before: d7d3399066bfa54a6ad29cbc2fa80c2784cc2799
plan_head_after: 3e7e10b2123a5489244d4647c17a9b4ab01b12a7

tech-stack:
  added: []
  patterns:
    - "QPicture recordings of hidden real widgets (WA_DontShowOnScreen) with numbered circles, replayed by the guide at the pane's width and the screen's pixel ratio"
    - "a process moved into a scratch folder before the app is imported; every way out (network, process list, message box, second window) raises or answers nothing"

key-files:
  created:
    - scripts/guide/capture_pictures.py
    - scripts/guide/surfaces.py
    - scripts/guide/sample.py
    - scripts/guide/privacy.py
    - scripts/guide/pictures.json
    - kicad_lib_manager/widgets/pic_browser.py
    - kicad_lib_manager/resources/guide/ (21 .pic files)
    - docs/images/main-window.png
    - docs/images/commit-changes.png
    - tests/test_guide_pictures.py
    - .planning/phases/22-correcting-parts-and-git/deferred-items.md
  modified:
    - kicad_lib_manager/widgets/help_dialog.py
    - kicad_lib_manager/selftest.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/ (object names: library_table, commit_changes_dialog, first_run_dialog, new_collection_dialog, path_vars_dialog, backup_dialog, atomic_check_dialog, catalog_dialog, import_dialog)
    - README.md
    - CLAUDE.md
    - tests/README.md
    - tests/test_selftest.py
    - tests/test_guide_matches_app.py
    - .gitattributes

key-decisions:
  - "One engine, one command: env/Scripts/python.exe scripts/guide/capture_pictures.py makes every picture and the README PNGs; the final capture runs on the normal windows platform (Windows 11 style, 200 percent layout), every window hidden"
  - "A picture's table rows carry the label of the control in the window; the capture refuses a label that is no text of the window, a text of this PC and a second window, so the tests compare names, counts and labels, never pixels"
  - "The Git menu table keeps its shortcut column inside the numbered table; the pinned menu test reads the new rows"
  - "Windows that need a real vendor package (import form, preview, result) and the migration window are not drawn"

patterns-established:
  - "surfaces.py builds the real window on a made-up collection (Example_Parts) and a real scratch Git repository; sample files use Windows line ends"
  - "a window's controls get their object names from the existing named_widgets decorator"

requirements-completed: []

coverage:
  - id: D1
    description: "Numbered pictures of the windows of this phase (Git menu, Commit Changes, Remote, push step, History, Git Name and Email, replace box, Delete Part, Part Deleted) and of the older windows, each with a table that matches"
    verification:
      - kind: unit
        ref: "tests/test_guide_pictures.py"
        status: pass
    human_judgment: true
    rationale: "Whether every picture reads well and every circle sits on the right control is for the owner's eyes: the 22-23 hand test looks at the exported PNGs and at the guide pages"
  - id: D2
    description: "The pictures ship in the app and the compiled self check proves one can be read and drawn"
    verification:
      - kind: unit
        ref: "tests/test_selftest.py#test_a_missing_guide_picture_is_reported"
        status: pass
    human_judgment: false
  - id: D3
    description: "Nothing of this PC, account or collection is in a picture; no window reaches the desktop while drawing"
    verification:
      - kind: unit
        ref: "tests/test_guide_pictures.py#test_the_capture_stops_with_the_text_it_refuses"
        status: pass
      - kind: unit
        ref: "tests/test_guide_pictures.py#test_the_capture_command_makes_a_picture_and_leaves_the_user_folders_empty"
        status: pass
    human_judgment: true
    rationale: "Every picture was looked at; the owner should look again before the first public release"

duration: about 2h15m
completed: 2026-12-08
status: complete
---

# Phase 22 Plan 24: User Guide pictures Summary

**The User Guide shows 21 numbered pictures of the real windows (Git menu to Restore Backup), each with a table of what its controls do; one command makes them again, the compiled self check proves they ship, and tests keep picture, control list and table in agreement.**

## Performance

- **Duration:** about 2 h 15 min (the start time was not recorded; the first commit is at 03:42 UTC, the last at 04:52 UTC)
- **Tasks:** 4 (tracer, windows of the phase, older windows, tests and docs)
- **Commits:** 4 (measured from the ledger: `d7d3399..3e7e10b`)
- **Files changed:** 49

## Accomplishments

- **Engine** `scripts/guide/capture_pictures.py` (from the owner's qt-doc-pictures skill, adapted): hidden windows (`WA_DontShowOnScreen`), the app's own `render_picture`, per-picture margin, menu rows with the circle after the label, refusal of a label that is no text of the window, of a text of this PC (`privacy.py`), of every dialog or menu that would open a window of its own and of a second visible top-level window. Stale `.pic` files are removed; `--only` and `--png-out` help while working.
- **Surfaces** `scripts/guide/surfaces.py`: a process moved into a scratch folder before the app is imported (APPDATA, USERPROFILE, HOME, XDG, KiCad config, Git global and system settings, path variables), the app's own scratch switch, and every way out replaced (network openers, `gitsync._start_process`, process list, message boxes). Windows are built from the app's real classes on the made-up collection `Example_Parts` and, where Git matters, a real scratch repository (commits dated and signed by `Alex Example`).
- **PictureBrowser** replaces the guide's QTextBrowser: plain file names inside `resources/guide` only, width cut to the pane, sharp at any pixel ratio, refit on show and resize; links and the saved place of the guide are unchanged. `selftest.py` loads and draws every picture a page names.
- **Pages:** 21 pictures with a table each on Library Tree (4.1), Selecting Libraries (right-click menu), Library Folder (setup window, New Library Collection, path variables), Importing Parts (start page, replace box), Library Catalog, Git (menu, Commit Changes, Remote, push step, History, Git Name and Email) and Restoring Backups. The tables took over the sentences and bullets they repeated.
- **README:** the main window and Commit Changes as PNG with alt texts (`docs/images`), made by the same command.

## The pictures

| Picture | Page | Controls |
|---------|------|----------|
| main-window-top | Library Tree | 7 |
| main-window-trees | Library Tree | 3 |
| tree-menu | Selecting Libraries | 3 |
| git-menu | Git | 7 |
| commit-changes-list | Git | 5 |
| commit-changes-commit | Git | 5 |
| remote | Git | 6 |
| git-step | Git | 3 |
| history | Git | 3 |
| git-identity | Git | 6 |
| replace-box | Importing Parts | 4 |
| import-start | Importing Parts | 3 |
| delete-question | Library Tree (Deleting a part) | 4 |
| part-deleted-result | Library Tree (Deleting a part) | 4 |
| part-deleted-commit | Library Tree (Deleting a part) | 4 |
| atomic-check | Library Tree (Atomic parts) | 5 |
| first-run | Library Folder | 4 |
| new-collection | Library Folder | 6 |
| path-vars | Library Folder | 4 |
| restore-backup | Restoring Backups | 6 |
| catalog | Library Catalog | 6 |
| (README only) main-window, commit-changes | README.md | 0 |

Total size of `kicad_lib_manager/resources/guide`: **677,625 bytes** (21 files, 0.68 MB; the limit is 3 MB); README PNGs 188,465 bytes.

**The one command:** `env/Scripts/python.exe scripts/guide/capture_pictures.py` (about 6 minutes). Drawn on the `windows` platform, style `windows11`, light theme, 200 percent layout.

## Task commits

1. **Task 1 (tracer): the main window, real widget to guide and self check** - `ad96c15` (feat)
2. **Task 2: the windows of this phase** - `5059341` (feat)
3. **Tasks 3 and 4: the older windows, README pictures, tests and docs** - `5f1925d` (feat)
4. **Fix: the right-click menu picture wide enough for its circle** - `3e7e10b` (fix)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] help_dialog.py lost its CRLF line ends in the tracer commit** - found while checking `git diff --numstat`: a `sed -i` on a CRLF file in task 1 made the whole file LF (`ad96c15`). Restored by converting back to CRLF in `5059341`; the diff against the base is the page edits only. Every later edit of a CRLF file used the Edit tool.

**2. [Rule 3 - Blocking] Tasks 3 and 4 are one commit.** The README tests need the README text and the PNGs, which need the Task 3 pictures to be in the same state as the spec, so the two were committed together (`5f1925d`).

**3. [Rule 2 - Missing] `test_guide_matches_app.py` changed in two places.** The Git menu test reads the rows of the numbered table (number, item, text, shortcut) instead of the old three-column table; the bold-name test skips the name cell of a picture's table, which the capture checks against the window's own text (a sample part, host or count is in it).

### Plan-versus-code notes

- The plan listed `kicad_lib_manager/widgets/help_dialog.py`'s pinned phrases to stay; four sentences were kept word for word where a table row replaced a bullet (`Keep Part is the safe answer`, `Only a click on Delete Part deletes anything`).
- Object names were added by `@named_widgets` for the main window, the trees (`symbolTree`, `footprintTree`, headings), first run, New Library Collection, KiCad path variables, Restore Backup, Check Atomic Parts, the catalog's search, buttons and list and the import window's three start buttons, plus two headings of Commit Changes (`changesHeading`, `messageTitle`). The "Add This Library" button of the catalog is named by the surface, because the details page builds it as a local.
- The mandatory first read of the workflow bundle was read in part (the execute-plan workflow and the summary template, the first 700 of 2422 lines); the checkpoint, worktree and example references were not read in full.
- No hand edit of any `.pic`; every picture was made by the command and looked at as a PNG.

**Total deviations:** 3 auto-fixed. **Impact:** none on behaviour; the app's windows only gained object names.

## Windows left out

- The import window's form, preview and result (needs a real vendor package; the replace box and the start page are drawn, and the result view is drawn through Part Deleted, which uses the same layout and Commit step).
- The migration window (needs a v1 collection with a migration plan).
- The library catalog's Add preview (needs a download); the catalog is drawn with the app's own curated entry, offline.

## Issues Encountered

- `deferred-items.md` lists four things found in the real windows and not fixed (Commit Changes hides the part names at its minimum width; Part Deleted lists a library file twice after a last part; a tall empty band in the first-run window; the app's own Git calls read the system-wide Git settings).
- A first draw showed `This part is not committed yet` for a committed part: the app's Git calls read the machine's `core.autocrlf` while the sample files had LF ends. The sample files now use Windows line ends.

## Known Stubs

None.

## Threat Flags

None new. T-22-63 (private data in a picture): made-up data only, a process moved into a scratch folder (the test checks the user folders stay empty), `privacy.py` runs on every text while drawing and on the committed files, every picture was looked at. T-22-64 (a page loading another file): `PictureBrowser` loads plain names from the guide folder only (tested with `..`, a URL, a drive path and an upper-case name).

## What the hand test of 22-23 should look at

- Every picture of the exported set once: numbers on the right control, nothing cut, nothing that looks like this PC.
- The guide at its first size on Git (4.6.1 to 4.6.5), Library Tree (4.1, Deleting a part), Importing Parts (4.4.8) and Library Folder (3.1.3 to 3.1.5): no sideways scroll bar, the tables read well, the page is not too long now.
- The README on GitHub: both PNGs and their alt texts.
- The compiled app's `--selftest` (the guide check now draws every picture).

## Next Phase Readiness

Ready for 22-23 (the gate plan). Requirements GIT-01, GIT-03, PART-01 and PART-02 stay unmarked: 22-23 declares them too.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-08*

## Self-Check: PASSED

- Created files exist: `scripts/guide/capture_pictures.py`, `surfaces.py`, `sample.py`, `privacy.py`, `pictures.json`, `kicad_lib_manager/widgets/pic_browser.py`, `tests/test_guide_pictures.py`, `docs/images/main-window.png`, `docs/images/commit-changes.png`.
- Commits `ad96c15`, `5059341`, `5f1925d` and `3e7e10b` are ancestors of HEAD; `git rev-list --count d7d3399..HEAD` was 4 before this summary.
- The quick gate is green: 8613 passed, 4 skipped (before this plan: 8587 passed, 4 skipped). The modules `test_guide_pictures`, `test_help_dialog`, `test_selftest`, `test_plain_language`, `test_guide_matches_app`, `test_git_surfaces` and `test_docs_split` pass on their own with `-n 0` and with workers.
- The pre-publish scan was clean on every commit.
