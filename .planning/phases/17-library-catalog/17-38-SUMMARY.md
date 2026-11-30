---
phase: 17-library-catalog
plan: 38
subsystem: verification
tags: [owner-check, rehearsal, live-run, library-catalog, kicad-way, d-38, d-40, d-41, d-43, d-44, d-45, d-46, d-49, cat-04, cat-07, cat-09, cat-10]

requires:
  - phase: 17-library-catalog
    provides: the KiCad-way install, update and remove (17-28 to 17-36) and their documentation (17-37)
provides:
  - the D-45 owner check, passed: a library of KiCad's list installed with the app is one copy in KiCad's own add-on folder that KiCad's Plugin and Content Manager lists, updates and removes, and each side sees the other's changes
  - the owner's findings list for the fix plan (layout of the catalog pages, messages, waiting state, wording)
affects: [phase-17-fix-plan, phase-17-review]

actuals:
  tasks: 3
  commits: 1

key-files:
  created:
    - .planning/phases/17-library-catalog/17-38-SUMMARY.md
  modified: []

key-decisions:
  - "The update test used a scratch record whose Generic entry was set to 0.5.0 and given a stable 0.5.0 version entry: the app offers an update only when the installed version's status is known (D-40, KiCad's rule), which a bare version change does not give"
  - "Offline was simulated for the app only, with HTTPS_PROXY and HTTP_PROXY pointing at a closed local port in the app's shell, so the machine stayed online"
  - "Generate Tables was run in the rehearsal on an exact copy of the real KiCad 10.0 tables and not on the real ones: the live Destination is KiCad's global settings folder, and the copy already proves the PCM_ rows are kept"

requirements-completed: [CAT-04, CAT-07, CAT-09, CAT-10]
---

# 17-38: the owner check of the KiCad way (D-45)

**Result: PASS, with a findings list.** On the real KiCad 10, a library of KiCad's add-on list installed with the
app is one copy in KiCad's own add-on folder. KiCad adds its `PCM_` rows itself at its next start, its Plugin and
Content Manager lists the package under Installed with the right version and repository and no error, and a remove
on either side is seen by the other. The app refuses every write while KiCad runs. The owner's findings are about the
catalog pages' layout and wording; they go to one fix plan before the phase review.

## Task 1: the gate (green before any owner step)

| Check | Result |
|-------|--------|
| `pytest --full` (junit.xml) | 5913 passed, 4 skipped, 43 corpus deselected, 5 min 45 s |
| `check_skip_budget.py --max-skips 10 --min-passed 5300` | passed (4 skips) |
| `prepublish_scan.py --tree` | clean, 580 files |

## Task 2: the rehearsal with `--scratch-root`

`<r>` is `<backup folder>/kicad-way-rehearsal`. The agent copied `<KiCad config>/10.0` to `<r>/scratch/kicad/10.0`
and `<Documents>/KiCad/10.0/3rdparty` to `<r>/scratch/documents/KiCad/10.0/3rdparty`, and set `KICAD10_3RD_PARTY`
in the scratch `kicad_common.json` to the scratch add-on folder.

**Guard (step 3):** KiCad was started only from a shell with `KICAD_CONFIG_HOME` and `KICAD_DOCUMENTS_HOME` on the
scratch copy. Configure Paths showed `KICAD10_3RD_PARTY` = `<r>/scratch/documents/KiCad/10.0/3rdparty` (and
`KICAD_USER_TEMPLATE_DIR` under the scratch documents folder) at the first start and at every later start. The app's
settings were created under `<r>/scratch/settings`, so the scratch switch was in force.

| Step | Result |
|------|--------|
| 1 Existing add-ons | PASS. Alternate KiCad Library (4.0.1, added 2026-10-21), KiCad Library for Arduino Modules and SparkFun read Installed with their versions and the scratch add-on folder; nothing downloaded |
| 2 Install | PASS. Generic Symbol Library 0.6.0 (gitlab franzee/kicad-addons, CC0, about 1 MB, not in the scratch record): `symbols/com_gitlab_franzee_kicad-addons_generic` and `resources/...` created, the record entry written (official repository, not pinned), the record backed up |
| 3 KiCad sees it | PASS. At its next start KiCad added `PCM_Generic` and `PCM_Generic-50` itself; Plugin and Content Manager > Installed (9) lists Generic 0.6.0, stable, no error |
| 4 Both sides | PASS. Update from the app 0.5.0 -> 0.6.0 (Keep Current Version first, then Update Library; folder replaced, record 0.6.0, backup made); Uninstall in KiCad -> the app reads Not installed; re-added and removed from the app -> Installed (8) in KiCad and KiCad dropped the `PCM_Generic` rows at its next start |
| 5 KiCad open | PASS. With KiCad open the licence page refuses ("Close KiCad first ...", only Back to List); with KiCad started during the preview, Add Library is refused, nothing installed, the download kept until Discard Download |
| 6 Pinned and offline | PASS. Pinned in KiCad -> the row reads Installed without the tick, Updates reads "Pinned in KiCad, so the app does not update it ...", no Update. Offline -> "Showing KiCad's add-on list from 2026-11-30. The current list could not be read right now."; Add -> "The download could not reach the server ..." and "Nothing was added. The downloaded copy was deleted." |
| 7 Second copy, Add by URL | Second copy not applicable (the collection's `ThirdParty` holds only Würth). Add by URL of the Arduino library's repository -> refused, pointing to its row |
| 8 Main window | PASS. The KiCad add-ons group has no tick boxes. SparkFun's 6 missing 3D models are genuinely absent from its package (for example `CP_Elec_5x4.4.step`), so the `${KICAD9_3RD_PARTY}` mapping works. Generate Tables into `<r>/scratch/kicad/10.0`: the 70 `PCM_` symbol rows and 84 `PCM_` footprint rows are identical before and after |

**Real folders before and after:** `<Documents>/KiCad/10.0/3rdparty` dated 2026-11-10 17:37:11 with 3 symbol
folders, before and after. `<KiCad config>/10.0/installed_packages.json` was saved again at 19:18 with content
identical to the morning copy: a KiCad session on the real settings closed then, outside the rehearsal; the app's own
real settings were not written during the rehearsal.

## Task 3: the live run

The agent copied the real `installed_packages.json`, `sym-lib-table` and `fp-lib-table` to
`<backup folder>/live/kicad-way/` first. The app started without `--scratch-root` and logged no scratch line.

| Step | Result |
|------|--------|
| 1 Existing add-ons | PASS. The three add-ons read Installed; Alternate 4.0.1, up to date, Folder `<Documents>/KiCad/10.0/3rdparty` |
| 2 Install | PASS. Generic Symbol Library 0.6.0 into the real add-on folder; the record lists it (9 packages, official repository, not pinned); the app backed up the record; the app wrote no table row |
| 3 KiCad sees it | PASS. KiCad added `PCM_Generic` and `PCM_Generic-50`; Plugin and Content Manager > Installed (9) lists it, no error |
| 4 Remove in KiCad | PASS once KiCad's Plugin and Content Manager window closed: KiCad rewrote its record without Generic and the app read Not installed (see finding F9 for the state while that window is open) |
| 5 KiCad open | PASS. Add refused with "Close KiCad first ...", only Back to List |
| 6 Generate Tables | Not run on the real global tables (key decision); proven on the exact copy in the rehearsal |

The owner then added Generic again with KiCad closed, and keeps it. The agent removed the empty
`.lib-manager-staging` folder the app had left in the real add-on folder.

## Findings for the fix plan (owner, 2026-11-30)

1. Catalog pages: fact rows too far apart (each row is its own section).
2. Buttons scroll away with the data on the Details pane; on every page the buttons must sit in a fixed row outside
   the scroll area, under it.
3. Messages move between pages (a refusal at the top of one page, at the bottom of another; "Downloaded and checked"
   at the top): one message area, outside the scroll, just above the buttons, on every page.
4. After a KiCad-way job the whole window greys out with no word while the main window re-reads the add-on group
   (slow with SparkFun): no hold for KiCad-way jobs, and a waiting bar where anything waits.
5. A pin symbol for a pinned package (list and Details).
6. The previous result strip stays after the state changes and after the window is reopened.
7. The heading "Libraries are installed in <collection>/ThirdParty" is wrong for KiCad's list.
8. An empty `.lib-manager-staging` folder is left in KiCad's add-on folder after a job.
9. While KiCad's Plugin and Content Manager window is open after an uninstall, the record still names the package
   and its folder is gone: the row reads "Problem: folder missing" with the collection wording (copied from another
   computer, Reinstall) and names the whole add-on folder.
10. Wording: "Up to date" when the installed version is unknown; the process name "(kicad)" in the refusal; Add by
    URL of an installed listed library says "Select ... to add it".
11. Add preview: "What will be added" reads as a loose list; Licence on its own line; the metadata.json note shown
    as an amber warning.
12. A Destination typed in the main window is lost on Rescan.

## Self-Check: PASSED
