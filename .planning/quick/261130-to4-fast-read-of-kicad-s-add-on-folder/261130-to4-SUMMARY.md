---
phase: quick-261130-to4
plan: 01
subsystem: kicad-add-on-folder-read
tags: [performance, scan_addons, kicad_files, cache, D-41, CAT-10]
requires: [CAT-10]
provides:
  - kicad_files.read_footprint_models (light 3D model-path reader with full-parse fallback)
  - library_scanner.AddonReadCache and scan_addons(cache=...)
  - MainWindow._addon_cache (one reuse store for the app's life)
affects:
  - kicad_lib_manager/kicad_files.py
  - kicad_lib_manager/library_scanner.py
  - kicad_lib_manager/main_window.py
tech-stack:
  added: []
  patterns: [light regex pass with proven-well-formed gate then full-parse fallback, stat-only package fingerprint, facts-then-checks split]
key-files:
  created:
    - tests/test_read_footprint_models.py
  modified:
    - kicad_lib_manager/kicad_files.py
    - kicad_lib_manager/library_scanner.py
    - kicad_lib_manager/main_window.py
    - tests/test_scan_addons.py
    - tests/test_main_window_addons.py
decisions:
  - "The reuse store is memory only (not persisted): see Persistence below"
  - "3dmodels/ is not part of the package fingerprint: the 3D model lines are recomputed from a fresh listing at every read"
status: complete
commits: 3
plan_head_before: aa9b92ab5fb388c8591403128273c9e5b1b6ab34
plan_head_after: 48d3588a68e973b21d7528db5efa39093eb69e38
actuals:
  tasks: 3
  commits: 3
completed: 2026-11-30
---

# Quick 261130-to4: Fast read of KiCad's add-on folder

The KiCad add-ons group no longer parses every footprint file in full to read its 3D model paths, and a re-read reads only the packages whose folders changed; on a copy of the real add-on folder (3 packages, 11,910 footprint files) the first read takes 5 s and an unchanged re-read 0.1 s.

## What was built

1. **Task 1 (tracer), commit ad722d3.** `kicad_files.read_footprint_models(path)` returns `FootprintModels(name, paths)` or the `Issue` of the full parse. A light pass over the text proves the file is exactly one balanced top-level list with every string closed (strings replaced by placeholders with one regex `sub`, then a paren reduction capped at 64 passes), reads the head, the name and the direct `(model ...)` children with C-level regex operations, and returns None for anything it cannot prove; `read_footprint_models` then runs `_parse(source, path.name)`, the call `load` makes, so every `scan.unreadable` line keeps its exact text. The string regex always succeeds from an opening quote (an unterminated string ends at the end of the text), so a crafted file of 200,000 escaped quotes stays linear. `_check_addon_models` uses it; `_check_model_files` (collection scan) is unchanged.
2. **Task 2, commit 8e6cf46.** `scan_addons` split into facts and checks. `AddonReadCache` (a lock-guarded dict of immutable per-package facts keyed by add-on folder and package id) keeps what was read, with a stat-only fingerprint (folders by name, files by name, size, `st_mtime_ns`, birth time where present) of the package's `symbols/<id>` and `footprints/<id>` folders, taken before the read. A link, a junction or any walk error gives no fingerprint, so that package is read at every read. Packages, library names, link statuses and the 3D model lines are rebuilt from the facts at every read, in the same order and with the same texts as before; `cache.retain` drops packages whose folders are gone.
3. **Task 3, commit 48d3588.** `MainWindow` creates one `AddonReadCache` in `__init__`, captures it before the thread starts in `_start_addon_read`, and passes `cache=` to `scan_addons`. It is never cleared on a library folder switch: every reuse is checked against a fresh fingerprint.

## Verification

- Quick suite (`env/Scripts/python.exe -m pytest`): 5743 passed, 3 skipped (symlink privilege and real-config skips), 91.8 s.
- Gates: `read_footprint_models` 1, `kicad_files.load(mod_file)` outside comments 2, `class AddonReadCache` 1, `AddonReadCache()` 1 and `scan_addons(...cache=` 1 in main_window.py; CRLF/LF line endings unchanged; pre-publish scan clean before each commit.
- Every existing test of tests/test_scan_addons.py and tests/test_main_window_addons.py passes unchanged.

### Read and parse counts of the 2,000-file test (tests/test_scan_addons.py)

Package `big` (1,990 footprint files in three .pretty folders) and `small` (10), one symbol file each. Counts are (symbol file reads, footprint file reads, full parses):

| Step | Reads |
|------|-------|
| First cached read | 2 symbols, 2,000 footprints, 0 parses |
| Second read, nothing changed | 0, 0, 0 (result equal) |
| One `small` footprint resized | 1 symbol, 10 footprints, 0 parses (result equals an uncached read) |
| One `small` footprint made malformed | 1 symbol, 10 footprints, 1 parse (the fallback); the `scan.unreadable` line equals the uncached one |

The window tests give the same picture: a second read with nothing changed reads no file; a new package is read alone (1 symbol, 1 footprint); a collection change flips a link status from `Missing FP` to `OK` with 0 reads.

## Real add-on folder timing

Read-only: the real add-on folder's `symbols/`, `footprints/` and `3dmodels/` (`<Documents>/KiCad/10.0/3rdparty`) were copied into a scratch folder outside the repository, timed there with `scan_addons(copy, prefix="PCM_", cache=AddonReadCache())`, and the scratch folder was deleted. Nothing in the real folder was written. 3 packages, 11,910 footprint files, 23 issue lines (cached, uncached and re-read results compared equal in the run).

| Read | Time |
|------|------|
| Before: owner's profile of the whole read | 70.7 s (69.8 s in the 3D model check) |
| Before: planning-time full parse of the 11,910 files | 22.5 to 24.6 s |
| First cached read (warm files) | 5.1 s |
| Same read without a cache (light pass, warm files) | 5.6 s |
| Unchanged re-read | 0.09 to 0.11 s |
| Re-read after resizing one footprint of the smallest package (35 files) | 0.12 to 0.13 s |

Caveat: the first read of the freshly copied files took 116 s and 134 s in the two runs (whichever read came first). That is the operating system reading just-written files cold (file scanning on the new copy), not parsing; the same files read 5 s later in the same run. On the owner's own folder, whose files are older and already scanned, expect the warm figure; a first read after a reboot that has to read cold files pays the disk once, with any reader.

## Persistence

The reuse store is memory only and is not saved. The owner allowed persisting it only if simple: it would need the saved scan's code-signature and size guards to stay correct after an app update, and Task 1 already makes the first read after a start a few seconds. `3dmodels/` is not part of the fingerprint because the 3D model lines are recomputed from a fresh directory listing at every read, which also covers a model path into another package's `3dmodels/` folder.

## Notes for the next start

The saved scan of the collection runs one full scan at the next start, because `scan_cache`'s code signature covers `library_scanner.py` and `kicad_files.py`, both of which changed.

## Deviations from Plan

None that change behaviour. Implementation choices inside the plan's design:

- **Unterminated-string test by parity instead of counting strings.** All closed strings become `""` and an unterminated one a single `"`, and at most one string can be unterminated (it runs to the end of the text), so an odd quote count in the placeholder copy is exactly "a string is unterminated". Same decision as the plan's "any quote beyond two per string", without a `findall` for every file.
- **The first string of the text is the name** when the head atom is followed by a quote, so the name needs one `search`; the `findall` of all string tokens runs only for files that contain a `model` atom.
- **Empty or whitespace-only text** is decided by the light pass (name None, no paths): the full parse would give the same, and the plan lists the empty file among the cases that run zero full parses.
- `_check_addon_models` no longer reads files or reports progress; the "Checking 3D paths" progress text moved into the package read, and the read of a package now does its symbols, then its footprint files, package by package (progress texts unchanged).

## Known Stubs

None.

## Threat Flags

None: no new network, auth or file-write surface; the store is memory only and the tests assert the add-on folder is unchanged by the reads.

## Follow-up candidates (not changed)

`library_scanner._check_model_files` (the collection scan and the catalog rescan) and `catalog/validate.py` (the download check) still read model paths with the full parse and could use `read_footprint_models`.

## Self-Check: PASSED

- Files: tests/test_read_footprint_models.py, kicad_lib_manager/kicad_files.py, kicad_lib_manager/library_scanner.py, kicad_lib_manager/main_window.py, tests/test_scan_addons.py, tests/test_main_window_addons.py all present.
- Commits ad722d3, 8e6cf46, 48d3588 are ancestors of HEAD.
