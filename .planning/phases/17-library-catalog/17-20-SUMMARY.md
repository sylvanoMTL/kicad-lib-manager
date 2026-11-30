---
phase: 17-library-catalog
plan: 20
subsystem: verification
tags: [owner-check, live-run, library-catalog, wurth, cat-12, d-24, d-26, d-27, d-30, d-35]

requires:
  - phase: 17-library-catalog
    provides: the passing rehearsal (17-19), Generate Tables keeping entry settings (quick 261129-kvy)
provides:
  - the owner's collection with WurthElektronik as a catalog entry (ThirdParty/WurthElektronik, catalog.json), the submodule gone, pushed
  - the real KiCad 10.0 tables and WE_3DMODEL_DIR pointing at the clone, with the Würth entries' (disabled) setting kept
  - one fix found by the live dry run (conversion check 1 and stale disabled entries)
  - the findings list for the phase review
affects: [phase-17-review]

actuals:
  tasks: 2
  commits: 2

key-files:
  created:
    - .planning/phases/17-library-catalog/17-20-SUMMARY.md
  modified:
    - scripts/catalog/wurth_to_catalog.py
    - tests/test_wurth_to_catalog.py

key-decisions:
  - "An entry under the old Würth path that the before snapshot marks disabled with its file already gone, and that Generate Tables removed as stale, is a note in check 1, not a refusal (2a97f2e); any other removal still refuses"
  - "At the owner's request the agent drove the real app offscreen on the real setup (no --scratch-root) and ran the shell steps; the owner did the KiCad check"
  - "KiCad 9.0's stale WE_3DMODEL_DIR (D-30) was fixed by the agent at the owner's request, after a backup and with KiCad closed; the script itself still never edits KiCad's settings"

requirements-completed: [CAT-12, CAT-06, CAT-09]
---

# 17-20: the live Würth conversion

**Result: PASS.** WurthElektronik is a catalog entry in the owner's collection. `ThirdParty/WurthElektronik` is a
plain clone recorded in `catalog.json`. The submodule is gone in commit `ff0efc6`, with the rollback tag
`pre-wurth-catalog` at `7ce400f`, and both are pushed. The real KiCad 10.0 tables point at the clone and keep every
Würth entry's `(disabled)` setting. `WE_3DMODEL_DIR` points at the clone's `3dmodels` in KiCad 10.0 and 9.0. The app
rescans with no warning. In KiCad a Würth part, its footprint and its 3D model load from the new folder.

The owner asked the agent to do the run itself. The agent drove the real app offscreen on the real setup and ran the
shell steps, checking with the owner between steps. The owner committed `REFLECTION.md`, answered each step and did
the KiCad check.

## Checks

| Check | Result |
|-------|--------|
| Live run, no scratch (D-35) | pass: every driver run checked that the settings ini is under `%APPDATA%\KiCadExtLibManager`, that the library root is `<main checkout>` and that there is no scratch line, and stopped otherwise; `--scratch-root` was never passed |
| KiCad closed for every write (D-25) | pass: kicad, eeschema and pcbnew were checked not running before each run; the script also checked ("KiCad is not running") |
| Verified bundle before any change | pass: `pre-wurth-catalog-start.bundle` "is okay" |
| Dry run without refusal | pass, after fix 2a97f2e |
| Apply with post-checks | pass |
| Rescan: zero missing Würth library or 3D model | pass ("No warnings.") |
| KiCad shows a Würth part with its 3D model | pass (owner) |
| Push of the collection and the tag | pass |
| Backups kept (D-27) | pass (deleted afterwards at the owner's request) |

## Task 1: the catalog Add, Generate Tables and the snapshots

- **Before the run:**
  - `REFLECTION.md` was committed in the main checkout (`7ce400f`, owner decision 2026-11-29). `git status` was clean on main.
  - The real settings ini, KiCad 10.0 and 9.0 `kicad_common.json`, sym-lib-table and fp-lib-table were copied to `<backup folder>\live\wurth-catalog-20261129\`.
- **Bundle:** `<backup folder>\pre-wurth-catalog-start.bundle` (9.8 MB), `git bundle verify` "is okay".
- **Before snapshot** (`<backup folder>\wurth-before.json`): 428 entries.
- **The Destination:** it was not KiCad's 10.0 settings folder, so one run set it and a restart then pre-selected from the real tables (the 17-19 gap).
  - On the start: 412 symbol and 44 footprint libraries, "No warnings.".
  - Existing sym-lib-table: 317 entries, 246 managed. Existing fp-lib-table: 111 entries, 26 managed.
- **Licence page:**
  - Proprietary, with the "Read the licence" link to `License_Terms_WE_KiCad_library.pdf`.
  - Size "about 2.7 GB". The licence tick was ticked.
- **Download and Check:** 371 s.
- **Preview:**
  - "Downloaded and checked: 403 symbol libraries and 43 footprint libraries", the same as the rehearsal.
  - `WE_3DMODEL_DIR` to `<main checkout>/ThirdParty/WurthElektronik/3dmodels`.
  - 2 libraries with the same name, starting unticked: Inductor_SMD_Wurth, Inductor_THT_Wurth.
- **Add Library and the refresh:** 21 s. The log:
  - "Added Würth Elektronik to the catalog: 403 symbol libraries, 43 footprint libraries."
  - "Moved 266 selected libraries from WurthElektronik/KiCad-Library to ThirdParty/WurthElektronik." (the rehearsal's number).
  - The duplicate-name warnings while the submodule was still there, as in the rehearsal.
- **`Change KiCad path variables?`:** answered Yes. The backup is `kicad_common.json_backup_6`.
- **Generate Tables** (Destination: KiCad 10.0 settings):
  - sym-lib-table: "preserved 71 external | added 241 from selection" and "Moved 240 entries of sym-lib-table to their new folder" (quick 261129-kvy). Six stale entries were removed: Inductor_Wurth_WE-SUKW and five MagIC_Wurth libraries, disabled in KiCad and gone from the submodule before this run.
  - fp-lib-table: "preserved 85 external | added 26 from selection", "Moved 26 entries".
  - Backups: `sym-lib-table_backup_1`, `fp-lib-table_backup_1`.
  - The real tables afterwards:
    - sym-lib-table holds 312 entries, 241 of them under ThirdParty and 0 under the old path. 240 Würth entries keep `(disabled)`. `Inductor_Wurth_WE-HCIM` is new upstream, so it had no old setting and is enabled.
    - fp-lib-table holds 111 entries, 26 under ThirdParty.
- **Rescan:** "Kept 267 selections after rescan", no Würth "3D model not found" or footprint line.
- **After snapshot** (`<backup folder>\wurth-after.json`): 423 entries.

## Task 2: the script, the checks in the app and KiCad, the push

- **Dry run 1** refused at check 1. Six entries under `WurthElektronik/KiCad-Library` had been removed by Generate Tables: disabled, with their files already gone before the Add. The rehearsal's tables never held them, so 17-19 could not show this.
  - Fixed in `2a97f2e` (GSD fast task): such an entry is now listed as a note. An enabled entry, or one whose file existed, still refuses.
  - Two tests were added. `tests/test_wurth_to_catalog.py --full -n 0`: 23 passed.
- **Dry run 2:** "the checks passed":
  - "KiCad is not running";
  - "note: 6 entries under WurthElektronik/KiCad-Library removed by Generate Tables (disabled, file already gone before the Add): ...";
  - "note: 1 new library under ThirdParty/WurthElektronik that the submodule did not have (added by the catalog): sym-lib-table Inductor_Wurth_WE-HCIM";
  - "snapshots: 272 entries under WurthElektronik/KiCad-Library before, 267 under ThirdParty/WurthElektronik after; check 1 ... and check 2 (none missing) passed";
  - "check 3 passed: every 3D model path the catalog variable points at exists in the clone".
  - The D-30 line named KiCad 9.0's stale `WE_3DMODEL_DIR`. Last line: "dry run only, nothing was written".
- **Apply** (`--apply --backup-dir <backup folder> --message "Replace the WurthElektronik submodule with the catalog entry"`):
  - bundle `<backup folder>\pre-wurth.bundle` written and verified;
  - tag `pre-wurth-catalog` at `7ce400f`;
  - gitlink and `.gitmodules` section removed, the empty `WurthElektronik` folder removed;
  - module data moved to `<backup folder>\wurth-modules`;
  - committed on main as `ff0efc6`: `.gitignore` (+`/ThirdParty/`), `catalog.json`, `.gitmodules`, `README.md`, `CLAUDE.md`, the gitlink removal.
  - Post-checks: "only Custom is a submodule (unchanged), .gitmodules has no Wurth section, nothing under WurthElektronik/ is tracked, catalog.json is tracked, git status is empty, ThirdParty is ignored".
  - The way back was printed and is saved as `WAY-BACK.txt` with both outputs in `<backup folder>\live\wurth-catalog-20261129\`.
- **`catalog.json`:** WurthElektronik, branch master, commit `e3c5b4b`, vars `WE_3DMODEL_DIR: 3dmodels`, licence acknowledged 2026-11-29.
- **The app afterwards** (live, no scratch line):
  - "8057 library files changed since the saved scan", then the full scan: 413 symbol and 44 footprint libraries, "No warnings.".
  - Rescan: the same, "Kept 267 selections after rescan".
  - Catalog row: "✓ Installed", Proprietary, 10.9 GB.
  - Details: version `e3c5b4b`, "Checked today ...: up to date", `WE_3DMODEL_DIR` "✓ set", 403 symbol and 43 footprint libraries.
- **KiCad 10 (owner):**
  - A test schematic: `Inductor_Wurth_WE-HCIM:070506_74432070506085` (L2, 85 nH).
  - Its footprint `Inductor_SMD_Wurth:L_Wurth_WE-HCIM-070506` on a test board.
  - The 3D viewer shows the model.
- **KiCad 9.0 (D-30):** the owner no longer uses KiCad 9 and asked the agent to fix the path anyway.
  - `WE_3DMODEL_DIR` there was set to `<main checkout>/ThirdParty/WurthElektronik/3dmodels`.
  - KiCad was closed and the file was backed up first (`kicad_common-9.0.json` in the live folder). Only that line changed.
- **Push** (owner's request): `git push` (`4f39aa9..ff0efc6 main -> main`) and `git push origin pre-wurth-catalog`. Main is in step with origin.
- **Backups (D-27):** kept through the run and the KiCad check, then deleted at the owner's request on 2026-11-30:
  `<backup folder>\pre-wurth-catalog-start.bundle`, `<backup folder>\pre-wurth.bundle`, `<backup folder>\wurth-modules`
  and the tag `pre-wurth-catalog` (locally and on origin). The live folder's copies of the settings and tables stay.
- **After the run (owner's requests, 2026-11-30):** `Inductor_Wurth_WE-HCIM` disabled in the KiCad 10.0 sym-lib-table
  (241 of 241 Würth entries disabled; a copy of the table from before is in the live folder); Git for Windows updated
  from 2.49.0 to 2.56.1.

## Fixes made during the run

| Commit | Fix |
|--------|-----|
| 2a97f2e | conversion check 1 lists stale disabled Würth entries that Generate Tables removed instead of refusing, two tests |

## Findings for the phase review

1. `Inductor_Wurth_WE-HCIM` (new upstream) is enabled while every other Würth entry stays `(disabled)`, because a new library has no old setting to keep. The owner may want new libraries of a source to follow the source's existing entries, or a note in the log.
2. The rehearsal could not catch the stale disabled entries because its tables were Generate-fresh. A rehearsal should start from a copy of the real tables.
3. The app warns that Git 2.49.0 is below 2.49.1. The owner should update Git for Windows.
4. The app's remembered library root still names a deleted scratch collection from the rehearsal. It is skipped with a log line at each start and the app falls back to KiCad's folder; the next folder choice overwrites it.
5. Still open from 17-19 (findings 4 to 9):
   - the stale path-variable status in the catalog Details pane;
   - the wrong log line after No to a catalog variable;
   - the D-26 banner staying after Yes;
   - the Destination UX;
   - the two Elektuur rows and CB's Unknown size;
   - the size estimate against the size on disk (2.7 GB against 10.9 GB).

   17-19's findings 1 and 3 were fixed by quick 261129-kvy (flags kept, "Moved N entries" line), and finding 2 by the `REFLECTION.md` commit.

## Self-Check: PASSED

- 17-20-SUMMARY.md exists and holds no workstation path (`<main checkout>`, `<backup folder>` only).
- Commit 2a97f2e exists on main. The collection's ff0efc6 is on its origin.
