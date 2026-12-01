---
phase: quick-261201-eao
plan: 01
subsystem: kicad-add-on-folder-read
tags: [performance, persistence, scan_cache, AddonReadCache, D-41, CAT-10]
requires: [CAT-10]
provides:
  - library_scanner.AddonReadCache.load_once / restore / unsaved / mark_saved (strict, all-or-nothing JSON decode)
  - scan_cache.save_addon_store / load_addon_store (ADDON_FORMAT = 1)
  - settings.scan_cache_folder / addon_read_store_file (scan_cache/addons-<hash16>.json)
affects:
  - kicad_lib_manager/library_scanner.py
  - kicad_lib_manager/scan_cache.py
  - kicad_lib_manager/settings.py
  - kicad_lib_manager/main_window.py
  - kicad_lib_manager/widgets/help_dialog.py
  - CLAUDE.md
tech-stack:
  added: []
  patterns: [kept file guarded by format + code signature + folder key + size cap, change/saved counters per add-on folder, strict decode of untrusted JSON]
key-files:
  created: []
  modified:
    - kicad_lib_manager/library_scanner.py
    - kicad_lib_manager/scan_cache.py
    - kicad_lib_manager/settings.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_scan_addons.py
    - tests/test_main_window_addons.py
decisions:
  - "The kept read is one file per add-on folder, addons-<hash16>.json in the scan_cache folder beside settings.ini; --scratch-root moves it like the saved scan"
  - "Write rule: a read that changed the store writes it; a read that reused every package and dropped none leaves the file alone; a failed write is silent and retried at the next read"
  - "The fingerprint stays stat-only: _is_link_stat, _addon_folder_entries and _addon_fingerprint are byte-for-byte unchanged"
status: complete
commits: 3
plan_head_before: 725c13f54efe50610b45cd2f5b247a7b24bc0142
plan_head_after: a23694cf06c24c7b29cd1cb9a8347115e2cfd014
actuals:
  tokens: 40000
  tasks: 3
  commits: 3
completed: 2026-12-01
---

# Quick 261201-eao: Keep the KiCad add-on read across app starts

From the second app start on, the KiCad add-ons group is built from a kept file in the settings folder: on a copy of the real add-on folder (3 packages, 11,910 footprint files) a start with nothing changed makes 0 file reads, loads the file in 0.19 s and reads in 0.09 s, against 5.6 s (warm) or about 2 minutes (cold) before.

## What was built

1. **Task 1 (tracer), commit 5460676.** `AddonReadCache` counts changes and saved changes per add-on folder (`put` and a dropping `retain` add one), and gains `unsaved`, `mark_saved`, `restore` and `load_once`. `restore` decodes every package first with a strict decoder (exact lengths, exact types, no bool for int, no NaN or infinite birth time, folder id without separators or a leading dot, relative paths inside the package's own folders, an unreadable model has no paths and its own `[rel] ` prefix) and takes nothing on any error or duplicate id. `scan_cache.save_addon_store` and `load_addon_store` carry the saved scan's guards: format number, non-empty code signature, add-on folder key, `MAX_CACHE_BYTES` (checked with stat before reading), `parse_constant` refusing NaN, `RecursionError` caught, atomic write through `fsutil.atomic_write_text`; neither function raises, logs or returns an Issue. `settings.scan_cache_folder()` and `addon_read_store_file(folder, third_party)` give the path; `scan_cache_file` now uses the folder function (same path as before). The main window captures the scan_cache folder on the GUI thread, loads the kept read once per add-on folder inside the add-on read task before `scan_addons`, and saves after it. `_is_link_stat`, `_addon_folder_entries` and `_addon_fingerprint` are unchanged (checked against HEAD 725c13f by AST).
2. **Task 2, commit b822ef6.** Module-level tests in tests/test_scan_addons.py: round trip, reload after each of the 14 changes with the exact set of files read, 2,000-file folder after a reload, 25 bad-file variants (plus missing and oversized), empty code signature, write rule, deleted file, scratch switch and naming, two saves at once, `load_once`.
3. **Task 3, commit a23694c.** CLAUDE.md (Saved scan bullet) and the User Guide's saved-scan paragraph say deleting the kept files is safe.

## Read counts (symbol files / footprint files / full parses)

| Test | Counts |
|------|--------|
| Window: second start, nothing changed (new `AddonReadCache`, same settings) | 0 / 0 / 0, same group rows, add-on folder unchanged |
| Window: second start, kept file corrupt | 1 / 1 / 0, no exception, no log line, file written again |
| Window: second start, one of two packages changed | 1 / 1 / 0 |
| Module: reload, nothing changed | 0 / 0 / 0 |
| Module: reload after each change | exactly the symbol and footprint files of the touched packages (nothing for names, prefix, known_fp, 3dmodels changes and package_deleted) |
| Module: 2,000-file folder after a reload | 0 / 0 / 0; one `small` footprint resized: 1 / 10 / 0; both equal to an uncached read |
| Module: any bad kept file | full read 2 / 2 / 0 (the test folder), then written again |

## Real add-on folder timing

Read-only copy of `<Documents>/KiCad/10.0/3rdparty` (`symbols/` and `footprints/` byte for byte, `3dmodels/` as zero-byte files of the same names) in a scratch folder `<copy>`; the kept file was passed directly (no QSettings). 3 packages, 11,910 footprint files, 70 symbol files, 23 issue lines. Each start in its own process, each twice; every result equalled the uncached read. The copy and the kept file were deleted afterwards and no measuring process is left.

| Step | Load | Read | Save | Symbols / footprints / parses | Equal to uncached |
|------|------|------|------|-------------------------------|-------------------|
| Warm-up: uncached read of the fresh copy (cold files) | - | 115.6 s | - | 70 / 11,910 / 0 | - |
| Start 1: no kept file | 0.00 s | 5.57 s, 5.56 s | 0.20 s, 0.19 s | 70 / 11,910 / 0 | yes, yes |
| Start 2: kept file, nothing changed | 0.19 s, 0.18 s | 0.09 s, 0.09 s | 0.00 s (nothing to write) | 0 / 0 / 0 | yes, yes |
| Start 3: one newline appended to a footprint of the smallest package (35 files) | 0.18 s, 0.20 s | 0.12 s, 0.12 s | 0.04 s, 0.04 s | 1 / 35 / 0 | yes, yes |

Kept file size: 3.97 MB (about 330 bytes per footprint file).

Before (261130-to4): 5.1 s warm first read, 116 to 134 s cold first read of a fresh copy, and the owner's 90 s of "Refreshing the KiCad add-ons list in the main window..." on the first start after a reboot. Now the first read of a start is the load (0.19 s) plus the stat walk (0.09 s) when nothing changed.

After a reboot the start still walks the add-on folders' directory entries (stat only, no file content, 3 packages and about 12,000 files); that is what remains of the cold read. It could not be measured here (no reboot), so the cold-metadata cost of that walk is not in the table.

## The write rule

The owner asked for the file to be written "after every successful read". The rule chosen: a read that changed the store (a package read or dropped) writes it atomically; a read that reused every package and dropped none leaves the identical file as it is (no write, so nothing for a cancelled read or a start with nothing changed to race over); a failed write is silent and done again at the next read; `mark_saved` stores the exact change count written, so a slower older save that lands last makes the next read write again. A file deleted while the app runs comes back at the next change or the next start. After every save that returned True, a fresh cache loaded from the file holds the same entries and has nothing left to write (tested).

## Saved scan and code signature

The collection's saved scan runs one full scan at the next start, because `scan_cache._code_signature()` covers scan_cache.py and library_scanner.py, both of which changed. The kept add-on read is invalidated the same way by any later change to the scanner code (one full add-on read after such an app update).

## Verification

- Quick suite (`env/Scripts/python.exe -m pytest`): 5795 passed, 3 skipped (symlink privilege and real-config skips), 105 s.
- tests/test_main_window_addons.py, test_scan_addons.py, test_scan_cache.py, test_layering.py, test_isolation.py, test_help_dialog.py, test_docs_split.py pass.
- Gates: `save_addon_store` 1, `load_addon_store` 1, `addon_read_store_file` 1, `scan_cache_folder` 1, `scan_cache.save_addon_store(` 1 and `cache.load_once(` 1 outside comments in main_window.py, the two "memory only" notes 0, fingerprint-functions gate 1, line-ending gate 0 (CRLF and LF files kept their endings), User Guide and CLAUDE.md sentences 1 each.
- Pre-publish scan clean before each commit.

## Deviations from Plan

None - plan executed as written. Two small notes inside the design:

- A birth time in the kept file must be an int, a finite float or null (the plan said int, float or null); NaN and infinity are refused in the decoder as well as by `parse_constant`.
- The Task 2 tests compare the files read after a reload with the files on disk of the touched packages, instead of a hand-written count per change.

## Known Stubs

None.

## Threat Flags

None beyond the plan's register: the kept file lies only in the settings folder's `scan_cache` folder; nothing is written in KiCad's add-on folder, KiCad's config or the collection (the window test asserts the add-on folder snapshot is unchanged and the file's parents).

## Self-Check: PASSED

- Files: kicad_lib_manager/library_scanner.py, scan_cache.py, settings.py, main_window.py, widgets/help_dialog.py, CLAUDE.md, tests/test_scan_addons.py, tests/test_main_window_addons.py all present.
- Commits 5460676, b822ef6, a23694c are ancestors of HEAD.
