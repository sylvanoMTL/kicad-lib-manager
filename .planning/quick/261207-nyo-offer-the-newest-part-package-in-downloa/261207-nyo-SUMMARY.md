---
phase: quick-261207-nyo
plan: 01
subsystem: importer, import window
tags: [downloads-offer, zip, central-directory, import-dialog]
requires: []
provides: [downloads.newest_part_zip, downloads.holds_part, downloads.DownloadsOffer, package.member_kind]
key-files:
  modified:
    - kicad_lib_manager/importer/downloads.py
    - kicad_lib_manager/importer/package.py
    - kicad_lib_manager/widgets/import_dialog.py
    - kicad_lib_manager/widgets/help_dialog.py
    - tests/test_import_downloads.py
    - tests/test_import_dialog.py
    - tests/test_importer_layering.py
    - tests/test_help_dialog.py
    - tests/conftest.py
decisions:
  - "The Downloads offer reads the names of a zip (and of up to 5 zips inside it, from memory), never unpacks and never opens a cloud-only file"
  - "Any doubt means no part: damaged, encrypted, hostile name, too many entries, a nested zip over 50 MB or a sixth nested zip"
  - "The kinds come from package.member_kind (one public classification beside _classify), never a second list of extensions"
status: complete
commits: 2
plan_head_before: bcd62e8757922f3169963f82aefa997f67caa7dc
plan_head_after: bf75d9a96df2b97fdff57b165edd73845947c8fd
actuals:
  tokens: 40000
  tasks: 2
  commits: 2
---

# Quick Task 261207-nyo: the import window offers the newest zip that holds a part

The start page of the import window offers the newest zip of the Downloads folder that holds a symbol and a footprint (and no KiCad project), judged from the names inside the zip only; newer zips that are photos, projects, 3D models or legacy files are passed over.

## What was built

**Task 1 (6085622)** `importer/downloads.py`: `holds_part(path, cancelled=None)` returns the kinds (symbol, footprint, model) or `()`; `newest_part_zip(folder, cancelled=None)` returns a frozen `DownloadsOffer(path, mtime, kinds, any_zip)`. The names come from the central directory; a zip inside is read from memory (at most 5, at most 50 MB by header and by the bytes really read, a zip inside that is not opened). Cloud-only entries (OFFLINE, RECALL_ON_OPEN, RECALL_ON_DATA_ACCESS) are never opened. At most 1000 zips are looked into, newest first, ties by name; `cancelled()` ends the search. `package.member_kind(name)` is the one public classification (symbol, footprint, model, zip, or None) that the offer and the intake share. New tests in `tests/test_import_downloads.py`; layering entry `importer.downloads` now allows `importer.package`.

**Task 2 (bf75d9a)** `widgets/import_dialog.py`: the row reads `Newest part in Downloads: {name} ({age})`, a second muted line says `symbol, footprint, 3D model` (without the model when there is none); the second line always keeps its height, so the start window never changes size. `No part package found in your Downloads folder.` when there are zips and none is a part; the two older sentences stay. After 600 ms the row reads `Looking for a part in your Downloads folder...` (muted); Browse and a drop stay usable. The worker gets a per-lookup cancel event that a close sets (so Finishing never waits for a long search); Cancel of that close starts the lookup again and the cancelled one's answer is dropped. User Guide, Importing Parts > Start, says what is offered and that Browse takes any zip. Picture: `shots22/import_start.png` in the scratchpad (Segoe UI 9 through `QT_QPA_FONTDIR`).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical functionality] Tests could read the real Downloads folder**
- **Found during:** Task 2
- **Issue:** many dialog tests build `ImportCore()` without `downloads_dir`, so the default (Qt's Windows known-folder lookup, which USERPROFILE does not redirect) would now have its zips opened by the offer. The brief says tests never read the real Downloads folder.
- **Fix:** autouse fixture `_isolated_downloads_folder` in `tests/conftest.py` makes the Qt DownloadLocation answer no folder (the fallback is the per-test home, which has no Downloads); a test pins `default_downloads_dir() is None`.
- **Files modified:** tests/conftest.py, tests/test_import_dialog.py
- **Commit:** bf75d9a

**2. [Rule 1 - Bug avoided] Hostile names and encrypted members are no part**
- The plan lists encrypted zips; the intake also refuses hostile member names, so `holds_part` uses `package.hostile_reason` too (otherwise a zip the intake refuses would be offered). Size and compression-ratio checks of the intake are not repeated: the offer judges names and the nested-zip limit only.

**3. [Plan reading] A nested zip over the limit, damaged or the sixth one makes the whole zip "no part"**
- The plan says such a zip is "passed over"; read as: the outer zip is not offered (any doubt, as the intake would refuse it), not as: only that nested zip is skipped. Members of the nested zips count against `MAX_MEMBERS` together with the outer ones, as in the intake.

**4. [Test changes] Pinned texts changed by the plan**
- `Newest in Downloads:` became `Newest part in Downloads:` in the three dialog tests that pin it; the elision test no longer asserts the first letters of the name (the offscreen font is wide, the longer prefix leaves no room for them; it asserts the prefix, the whole age and the ellipsis). `_zip_at` now builds real part zips (the old `b"PK"` bytes are no zip); `wait_offer` also waits for the looking line to end. `newest_zip` and its two tests were removed as the plan says.

**5. [Plan scope] `package.py` and `conftest.py` touched**
- Neither is in the plan's file list; `member_kind` is the "small public function beside `_classify`" the plan's key link allows, and the conftest fixture is deviation 1.

## Verification

- `tests/test_import_downloads.py`, `test_importer_layering.py`: 57 passed (`-n 0`).
- `tests/test_import_dialog.py`, `test_help_dialog.py`, `test_plain_language.py`, with the two above: 488 passed, 3 deselected (`-n 0`).
- Quick gate (`pytest -x -q`): 7087 passed, 4 skipped (the four are the existing symlink and real-config skips), 145.7 s.
- CRLF files stay CRLF (checked with `file` after every edit); the pre-publish scan was clean before both code commits.

## Known Stubs

None.

## Threat Flags

None. T-nyo-01 (hostile zip read without a click): names only, entry cap, 50 MB counted nested limit, off the GUI thread, cancellable, every error means no part. T-nyo-02 (OneDrive hydration): cloud-only entries are never opened (tests with the three attribute bits).

## Notes for plans 22-20 and 22-21 (Replace in the import window)

- The start page's offer row is now two lines (`_offer_label` plus `_offer_kinds_label`) inside `_offer_row`; the slot height is constant, so anything added to the start page keeps the `_offer_slot` rule (retain size when hidden).
- `newest_zip` is gone; use `importer.downloads.newest_part_zip` / `holds_part`. `holds_part` is also a cheap way to ask "is this zip a part" from names alone.
- `ImportDialog` has a per-lookup cancel (`_offer_cancel`) and `_cancel_offer_for_close`, called next to `_cancel_probe_for_close` in `done` and `_upgrade_to_close`; a new background job of the start page should join those two places and `_on_finish_cancel`.
- Tests: the Qt Downloads location is empty in every test now (`_isolated_downloads_folder`); a test that wants a Downloads folder passes `downloads_dir=lambda: folder` as before. `_zip_at(folder, name, age, members=None)` builds a real part zip.

## Self-Check: PASSED

- 6085622 and bf75d9a are ancestors of HEAD; the four created or changed modules and both test files exist.
