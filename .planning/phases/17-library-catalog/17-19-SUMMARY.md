---
phase: 17-library-catalog
plan: 19
subsystem: verification
tags: [owner-check, rehearsal, real-network, library-catalog, wurth, d-26, d-35, d-37]

requires:
  - phase: 17-library-catalog
    provides: the catalog (17-11 to 17-18), the Würth conversion script (17-09), the scratch switch (17-27)
provides:
  - the live check of KiCad's add-on list with 4ms (D-37)
  - one end-to-end rehearsal of the Würth conversion on a --no-local copy, isolated by --scratch-root, with every D-26 check passing and a working way back
  - four fixes found by the rehearsal (catalog download stall window, conversion check 1, report encoding, way back)
  - the findings list for the phase review and the questions for the owner before 17-20
affects: [17-20]

actuals:
  tasks: 3
  commits: 9

key-files:
  created:
    - .planning/phases/17-library-catalog/17-19-SUMMARY.md
  modified:
    - kicad_lib_manager/catalog/gitnet.py
    - tests/test_gitnet.py
    - scripts/catalog/wurth_to_catalog.py
    - tests/test_wurth_to_catalog.py

key-decisions:
  - "The git stall window (http.lowSpeedTime) is 600 s, not 60 s: GitHub compresses the Würth repository for about 105 s and sends next to nothing meanwhile; the 4-hour clone cap still bounds a download"
  - "A library the catalog clone has and the old submodule did not (new upstream) is a note in check 1, not a refusal; anything else added, removed or changed still refuses"
  - "The way back no longer restores .gitignore, so ThirdParty stays ignored after it"

requirements-completed: []
---

# 17-19: Würth conversion rehearsal on a copy

**Result: PASS.** KiCad's add-on list was checked live with 4ms, then the whole Würth conversion ran once end to
end on a `git clone --no-local` copy of the collection (`<r>\collection`). Every app run used
`--scratch-root <r>\scratch`. Every D-26 check passed, the script applied and its post-checks passed, the app
rescanned the converted copy with no warning, and the way back brought the submodule back without a download.
The real app settings, the real backups and the real KiCad settings kept their dates and count.

Task 1 was run by the owner step by step. Tasks 2 and 3 were run by Claude at the owner's request: the real app
driven offscreen in-process on the copy (real network, real catalog flow, screenshots), then the script and the
checks from the shell. The rehearsal found four bugs, fixed under GSD fast tasks before the steps that needed
them; two of them (the stall window and the check 1 refusal) would have stopped the live run.

## Checks

| Check | Result |
|-------|--------|
| Every app run starts with the scratch line and writes only under `<r>\scratch` | pass (start line checked; the driver also aborted unless settings, saved scans, backups and KiCad's settings resolved under `<r>\scratch`) |
| D-37 list check with 4ms, then removed before the Würth snapshots | pass |
| Dry run without refusal | pass (after fixes d929451 and cc7dc5d) |
| Apply with post-checks | pass |
| Rescan of the converted copy, zero missing, zero Würth warnings | pass |
| Way back restored without download | pass (after fix cf61aff for .gitignore) |
| Real folders unchanged | pass |

## Task 1: the copy and the live check of KiCad's add-on list (owner)

- Real folders before: `settings.ini` 27/11/2026 15:12:20, KiCad 10.0 `kicad_common.json` 27/11/2026 14:50:30,
  real backups 364 files.
- The copy: `--no-local` clone, submodules filled from local data (Custom `bbd48c5`, WurthElektronik/KiCad-Library
  `ddb5a9e`); scratch KiCad 10.0 and 9.0 settings copied.
- First start: the scratch line, 412 symbol and 44 footprint libraries, no warnings. Generate Tables to
  `<r>\scratch\kicad\10.0`: sym-lib-table 71 external kept and 240 added (6 stale Würth entries removed), fp-lib-table
  85 external and 26 added; Yes changed `KICAD_LIB_GITHUB` and `CUSTOM_3DMODEL_DIR` in the scratch 10.0 settings only.
- KiCad's list live: 18 rows (Würth Elektronik and SparkFun once each, 16 from KiCad's list), 8 of them "Cannot be
  added yet" (Elektuur Style Symbol Library twice, Generic Symbol Library, KiCad FabLib, Kikakuka Footprints, KiKit
  Library, KiMesh, Nuova Elettronica Symbols Library).
- 4ms Kicad Libraries added from the list: 25 symbol and 29 footprint libraries with their plain `4ms_` names
  (`catalog.json`: `nickname_prefix` "", `addon_id` `com.github.4ms.4ms-kicad-lib`, KiCad's name), 312 MB on disk,
  one summary warning line for 4ms_IC's links to `PCM_Espressif` as expected; `/ThirdParty/` added to `.gitignore`.
  Then removed: `catalog.json` lists no library, the scratch tables hold no 4ms entry. Espressif was not added.
- Plan step gap: setting the Destination after the start does not tick anything (pre-selection is on the first scan
  only, D-05) and a typed Destination is not remembered; the owner used Browse and restarted. 17-20's steps must set
  the Destination before the start.

## Task 2: Würth through the real catalog (driven by Claude)

- Before snapshot: 422 entries, 0 missing. The selection was the owner's: 240 symbol and 26 footprint Würth
  libraries, so "Moved 266" was expected (the plan's "about 89" predates the owner's current tables).
- First two attempts: Download and Check failed after about 66 s with "The download failed: fatal: fetch-pack:
  invalid index-pack output"; nothing was added and the copy was deleted, as designed. Reproduced by hand with the
  app's git settings: `curl 28 Operation too slow. Less than 1000 bytes/sec transferred the last 60 seconds`. GitHub
  counts the 15,503 objects in 4 s, then compresses 5,465 of them for about 105 s while sending next to nothing, so
  `http.lowSpeedTime=60` stopped every Würth download. Fixed in 45765f1 (600 s window; a stall now reads "GitHub sent
  almost nothing for 10 minutes, so the download was stopped. Try again later.").
- Third attempt: the button read "Download and Check (about 2.7 GB)"; the download took about 4 minutes (16 MiB/s
  once GitHub sent), the check went through 7,682 files; Download and Check took 340 s in all.
- Preview: "Downloaded and checked: 403 symbol libraries and 43 footprint libraries", into
  `<r>\collection\ThirdParty\WurthElektronik\`, `WE_3DMODEL_DIR` to its `3dmodels`. 403, not about 402: Würth added
  `Inductor_Wurth_WE-HCIM` upstream. Same name as libraries already there, starting unticked: Inductor_SMD_Wurth,
  Inductor_THT_Wurth.
- Add Library, refresh of the list: 20 s. Log: "Added Würth Elektronik to the catalog: 403 symbol libraries, 43
  footprint libraries.", "Moved 266 selected libraries from WurthElektronik/KiCad-Library to
  ThirdParty/WurthElektronik. Generate Tables rewrites their entries.", "Rescanned Würth Elektronik: 445 warnings"
  (all 445 are the twins' duplicate names while the submodule is still there; none is a 3D model or footprint-link
  line). The WE_3DMODEL_DIR question came up and was answered Yes (scratch settings only; backup
  `kicad_common.json_backup_2` under `<r>\scratch\backups`).
- Generate Tables: 241 symbol (the 240 plus the new `Inductor_Wurth_WE-HCIM`, ticked as a new library by D-18) and
  26 footprint entries; 71 and 85 external entries kept. Rescan: 815 symbol and 87 footprint libraries (both copies),
  267 selections kept, no Würth model or footprint line.
- After snapshot: 423 entries, 0 missing, 0 duplicates; 240 symbol and 26 footprint URIs moved from
  `WurthElektronik/KiCad-Library` to `ThirdParty/WurthElektronik`, no other field changed, one entry only after
  (`Inductor_Wurth_WE-HCIM`).
- Disk use: `ThirdParty\WurthElektronik` 11 GB (about 9.6 GB of files and 1.4 GB of git data; the catalog shows
  10.9 GB); the submodule's work tree was 9.1 GB.

## Task 3: the script, the rescan and the way back (driven by Claude)

- Dry run 1 refused at check 1 ("added: sym-lib-table Inductor_Wurth_WE-HCIM ..."): the script required identical
  snapshots, but the Add ticks a new upstream library (D-18). Fixed in d929451: an entry only in the after snapshot
  and under `ThirdParty/WurthElektronik` is a note; anything else still refuses.
- Dry run 2 passed every check, then stopped with `UnicodeEncodeError` while it printed the README diff
  (box-drawing characters) to a redirected cp1252 console. Fixed in cc7dc5d and eea3899 (backslashreplace).
- Dry run 3: "the checks passed": KiCad not running, `WE_3DMODEL_DIR` in the newest config is the clone's
  `3dmodels`, "note: 1 new library under ThirdParty/WurthElektronik that the submodule did not have (added by the
  catalog): sym-lib-table Inductor_Wurth_WE-HCIM", "266 entries under WurthElektronik/KiCad-Library before, 267 under
  ThirdParty/WurthElektronik after; check 1 ... and check 2 ... passed", "check 3 passed: every 3D model path the
  catalog variable points at exists in the clone". The D-30 line: "KiCad 9.0 still sets WE_3DMODEL_DIR to
  `<main checkout>\WurthElektronik\KiCad-Library\3dmodels`; set it to ... in KiCad 9.0 under Preferences > Configure
  Paths (this script never edits KiCad's settings)". Last line: "dry run only, nothing was written".
- Apply (`--backup-dir <r>\backup`): bundle written and verified, tag `pre-wurth-catalog`, gitlink and `.gitmodules`
  section removed, empty `WurthElektronik` folder removed, module data moved to `<backup folder>\wurth-modules`, one
  commit (`.gitignore`, `catalog.json`, `.gitmodules`, `README.md`, `CLAUDE.md`, the gitlink removal). Post-checks:
  "only Custom is a submodule (unchanged), .gitmodules has no Wurth section, nothing under WurthElektronik/ is
  tracked, catalog.json is tracked, git status is empty, ThirdParty is ignored".
- The app on the converted copy (scratch switch): "8057 library files changed since the saved scan" then the full
  scan: 413 symbol and 44 footprint libraries (Custom 11, Würth 446), 241 and 26 pre-selected, "No warnings.";
  Rescan the same, 267 selections kept, 14 s. The catalog row reads "✓ Installed", 10.9 GB.
- Way back (the printed steps): module data moved back, `checkout pre-wurth-catalog -- ...`, `submodule update
  --init` checked out `ddb5a9e` from the local objects in 64 s with no download; `submodule status` lists Custom and
  WurthElektronik/KiCad-Library again. Finding: the printed checkout also restored `.gitignore` from the tag, where
  the app's `/ThirdParty/` line was not committed yet, so the 11 GB clone showed as untracked (a `git add -A` would
  stage it). Fixed in cf61aff: the way back leaves `.gitignore` alone; the slow way-back test now checks that
  ThirdParty stays ignored.
- Real folders after the last run: `settings.ini` 27/11/2026 15:12:20, KiCad 10.0 `kicad_common.json` 27/11/2026
  14:50:30, real tables still 10/11/2026, real backups 364 files; the main checkout still at `4f39aa9` with both
  submodules.

## Fixes made during the rehearsal

| Commit | Fix |
|--------|-----|
| 45765f1 | catalog git stall window 60 s -> 600 s (`LOW_SPEED_TIME`), plain message for a stall (clone and fetch), two tests |
| d929451 | conversion check 1 lists a new upstream Würth library instead of refusing, two tests |
| cc7dc5d, eea3899 | conversion report survives a cp1252 console, one test |
| cf61aff | the way back keeps `.gitignore`, so ThirdParty stays ignored; tests updated |

The quick suite after 45765f1: 5,337 passed, 3 failed only under PowerShell (`tests/test_githooks.py` needs Git's
`usr\bin` on PATH; they pass from Git Bash, as in CI). `tests/test_wurth_to_catalog.py --full`: 21 passed.

## Findings for the phase review

1. **Live-run risk (pre-existing):** the real KiCad 10.0 sym-lib-table marks all 246 managed Würth entries
   `(disabled)`. Generate Tables drops the flags of a regenerated managed entry (`table.managed_flags_dropped`), so the
   live run would enable them in KiCad. The scratch tables held none, so the rehearsal could not show it. Owner
   decision needed before 17-20 (recommended: keep the flags and extras of a regenerated managed entry).
2. **Main checkout before 17-20:** an untracked `REFLECTION.md` (the owner's, from early 2026) is in the main
   checkout; the script refuses on untracked files, so it must be committed, moved or ignored first.
3. Generate Tables logs every moved Würth library as "Removed from sym-lib-table (deselected): ..." (240 names) and
   the same for fp-lib-table, although the same nicknames were written again with the new path. Alarming wording.
4. The catalog window keeps the path-variable status it read when it opened: after the Yes changed
   `WE_3DMODEL_DIR`, its Details pane still said "Set to a different folder" and offered Set Path Variables... until
   it was opened again.
5. After No to a catalog variable (`KICAD_4MS_LIBS`) the log said "KiCad still points at <collection>. Generate
   Tables and Install Part will offer the change again.", which is wrong for a catalog variable (goes with the
   path-variable dialog todo).
6. The D-26 amber banner raised by Generate stays after the Yes changed `KICAD_LIB_GITHUB`.
7. Destination: changing it after the start never ticks anything (D-05) and a typed Destination is not remembered.
8. The list shows two rows named "Elektuur Style Symbol Library" that cannot be told apart; CB KiCAD Libraries'
   size reads Unknown.
9. The catalog's size estimate ("about 2.7 GB") is GitHub's packed size; the installed library takes 10.9 GB.
   The licence page could say both.

## Self-Check: PASSED

- 17-19-SUMMARY.md exists and holds no workstation path (`<r>`, `<main checkout>`, `<backup folder>` only).
- Commits 45765f1, d929451, cc7dc5d, eea3899 and cf61aff exist on main.
