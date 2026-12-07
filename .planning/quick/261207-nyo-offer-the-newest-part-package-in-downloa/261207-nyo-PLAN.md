---
phase: quick-261207-nyo
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - kicad_lib_manager/importer/downloads.py
  - kicad_lib_manager/widgets/import_dialog.py
  - kicad_lib_manager/widgets/help_dialog.py
  - tests/test_import_downloads.py
  - tests/test_import_dialog.py
  - tests/test_importer_layering.py
  - tests/test_help_dialog.py
autonomous: true
requirements: [QUICK-261207-nyo]

must_haves:
  truths:
    - "The import window offers the newest zip of the Downloads folder that holds a part: at least one .kicad_sym and one .kicad_mod, in the zip itself or one level down in a zip inside it; a newer zip without both is passed over"
    - "A zip with only a 3D model, only old .lib/.mod files, a KiCad project (.kicad_pro anywhere in it) or anything else is never offered"
    - "The offer says what the zip holds: symbol, footprint and, when there is one, 3D model"
    - "When zips exist and none is a part the window says `No part package found in your Downloads folder.`; with no zip at all it says what it says today"
    - "Looking reads names only: nothing is unpacked to disk, no file is written, and a file that lives only in the cloud (OneDrive) is never opened, so looking never downloads it"
    - "A damaged, encrypted, locked, oversized or vanished zip is passed over without an error, a log line or a dialog"
    - "Nothing is opened by itself: Open stays the user's click, and Browse and a drop still take any zip or folder"
  artifacts:
    - path: kicad_lib_manager/importer/downloads.py
      provides: "newest_part_zip(folder, cancelled=None) -> DownloadsOffer, holds_part(path) -> tuple[str, ...], age_text"
      contains: "def newest_part_zip("
  key_links:
    - from: kicad_lib_manager/importer/downloads.py
      to: kicad_lib_manager/importer/package.py
      via: "the kinds come from STAGE_KINDS and the junk rule from _is_junk_name (or a small public function beside _classify), never from a second list of extensions"
---

<objective>
Offer a real part package in the import window, not just the newest zip.

Asked by the owner on 2026-12-07: "when importing a part, by default the latest .zip is selected (even if it contains something different that a symbol). Best fix would be to have a read of what is inside the .zip file, if it contains the relevant files used to create the atomic part."

Today `importer/downloads.newest_zip` compares dates and never opens a zip. A normal Downloads folder holds hundreds of zips and few of them are parts. This changes the older rule "the zip is only listed, never opened" of that module on the owner's request: its list of names is read now. Opening a package stays the user's click.
</objective>

<tasks>

<task type="auto">
  <name>Task 1: Find the newest zip that holds a part, from its names only</name>
  <files>kicad_lib_manager/importer/downloads.py, tests/test_import_downloads.py, tests/test_importer_layering.py</files>
  <read_first>kicad_lib_manager/importer/downloads.py, kicad_lib_manager/importer/package.py (STAGE_KINDS, _classify, _is_junk_name, _prescan, the caps, _stage_zip's nested rule), tests/test_import_downloads.py, the importer.downloads entry of tests/test_importer_layering.py</read_first>
  <action>
`holds_part(path) -> tuple[str, ...]`: the kinds a zip holds, in the order symbol, footprint, model, or () when it is no part. A part needs a symbol and a footprint and no .kicad_pro. Names are read from the central directory. A zip inside the zip is read from memory, only when its declared size is at most 50 MB, at most 5 of them, with the real bytes counted against the same limit while they are read; a zip inside that is not opened. A zip with more than package.MAX_MEMBERS entries is no part (the intake refuses it as well). Every error zipfile or the disk can raise means "no part".

`newest_part_zip(folder, cancelled=None) -> DownloadsOffer` (frozen dataclass: path or None, mtime, kinds, any_zip): list the zips once (the rules of today's newest_zip: not recursive, letter case ignored, no folders), sort them newest first, and return the first that holds a part. Stop when `cancelled()` is true and after 1000 zips. Two zips with one time are ordered by name, so the answer is stable.

Cloud-only files: on Windows a directory entry whose st_file_attributes has FILE_ATTRIBUTE_OFFLINE (0x1000), RECALL_ON_OPEN (0x40000) or RECALL_ON_DATA_ACCESS (0x400000) is never opened and counts as no part; any_zip is still true.

Remove newest_zip when nothing uses it any more. Keep the module free of Qt and free of writes. Update its docstring.
  </action>
  <behavior>
Tests with small real zips: a newer photo zip, a model-only zip, a legacy zip, a project zip and a symbol-only zip before an older part zip give the part zip; kinds with and without a model; upper-case extensions; `__MACOSX` names do not count; a part one level down counts and two levels down does not; a nested zip over the limit is passed over, also one whose header lies about its size; damaged, empty, encrypted and vanished zips are passed over; too many entries; a cloud-only entry is never opened (the opener is a recorder that fails the test); cancelled stops the search; no zip, no part, missing folder; nothing is written (the folder listing and the temp folder are the same before and after).
  </behavior>
  <verify>
    <automated>env/Scripts/python.exe -m pytest tests/test_import_downloads.py tests/test_importer_layering.py -n 0 -q -p no:cacheprovider</automated>
    <fails_when>non-zero exit, or "failed" / "error" / "no tests ran" in the pytest summary line</fails_when>
  </verify>
  <done>The newest part package is found from names alone, and nothing else is ever offered.</done>
</task>

<task type="auto">
  <name>Task 2: The start page of the import window says what it offers</name>
  <files>kicad_lib_manager/widgets/import_dialog.py, kicad_lib_manager/widgets/help_dialog.py, tests/test_import_dialog.py, tests/test_help_dialog.py</files>
  <read_first>kicad_lib_manager/widgets/import_dialog.py (_OfferLabel, the start page, _start_offer_lookup, _on_offer_found, the closing path), tests/test_import_dialog.py (the start page tests, _zip_at), kicad_lib_manager/widgets/help_dialog.py (Importing Parts > Start)</read_first>
  <action>
The lookup stays on its worker and passes a `cancelled` that is true once the window is closing, so closing never waits for a long search. While a search runs longer than a moment the row reads `Looking for a part in your Downloads folder...` in muted text; the user can Browse or drop a file meanwhile, and a late answer never replaces an opened package.

Texts: `Newest part in Downloads: {name} ({age})`, with a second muted line or a suffix that reads `symbol, footprint, 3D model` (`symbol, footprint` without a model). The name is elided in the middle first; the age and the kinds stay readable at the window's normal width. Tooltip: the full path as today. `No part package found in your Downloads folder.` when there are zips and none is a part; the two other sentences of today stay.

User Guide, Importing Parts > Start: the newest zip in the Downloads folder that holds a symbol and a footprint is offered, other zips are passed over, and it is never opened by itself; Browse takes any zip. Update the pins that hold the old sentence.

Look at the start page: render it offscreen to a PNG in the scratchpad (Segoe UI 9) and check it with the Read tool; do not commit the picture.
  </action>
  <behavior>
A newer zip that is no part is not offered; the offered line and the kinds; the two no-offer sentences; the worker's answer after a package was opened changes nothing; closing during a search ends it; Open opens exactly the offered file; nothing is opened without the click.
  </behavior>
  <verify>
    <automated>env/Scripts/python.exe -m pytest tests/test_import_dialog.py tests/test_help_dialog.py tests/test_plain_language.py -q -p no:cacheprovider</automated>
    <fails_when>non-zero exit, or "failed" / "error" / "no tests ran" in the pytest summary line</fails_when>
    <automated>env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider</automated>
    <fails_when>non-zero exit, or "failed" / "error" / "no tests ran" in the pytest summary line</fails_when>
  </verify>
  <done>The import window offers a part or says that there is none.</done>
</task>

</tasks>

<threat_model>
| ID | Category | Component | Severity | Disposition | Mitigation |
|----|----------|-----------|----------|-------------|------------|
| T-nyo-01 | Denial of service | a hostile or huge zip in Downloads is now read without a click | medium | mitigate | names only, no extraction, entry cap, 50 MB counted limit for a nested zip, off the GUI thread, cancellable, every error means "no part" |
| T-nyo-02 | Information disclosure | looking makes OneDrive download files | low | mitigate | cloud-only entries are never opened |
</threat_model>

<success_criteria>
- A Downloads folder whose newest zips are photos, projects and 3D models offers the newest real part.
- The quick gate passes, CRLF files stay CRLF, and the summary is in 261207-nyo-SUMMARY.md with a row in STATE.md's Quick Tasks Completed table.
</success_criteria>
