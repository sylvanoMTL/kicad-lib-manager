---
phase: 17-library-catalog
plan: 30
subsystem: catalog
tags: [kicad, plugin-content-manager, download, zip-safety, sha256, redirects]

requires:
  - phase: 17-library-catalog
    provides: "17-28 pcm_ops.stage_install, pcm_zip.extract_checked (first cut), kicad_pcm, tests/pcmfixtures.py"
provides:
  - "catalog/pcm_download.py: download_package, a hashed, capped, cancellable https download with a safe-address and redirect rule"
  - "catalog/pcm_zip.py: inspect_zip (header checks before any write) and the full extract_checked"
  - "importer/package.py: hostile_reason and ratio_exceeded public and shared"
  - "pcm_ops.stage_install default fetch, DOWNLOAD_STEP and CHECK_STEP progress"
  - "tests/conftest.py _no_package_network guard; catalog.pcm_download registered as a network module"
affects: [17-31, 17-32, 17-33, 17-34, 17-35, 17-38]

actuals:
  tokens: 16000
  tasks: 3
  commits: 3
plan_head_before: be383401ffa95f19906c765e825c895557e8d729
plan_head_after: e20f003e359decfc1146d284208ecef22d6255c8
commits: 3

tech-stack:
  added: []
  patterns:
    - "a network module is registered in NETWORK_MODULES and the suite replaces its _default_opener (conftest autouse) so no test can reach the network"
    - "a zip is judged on its headers first (inspect_zip), then unpacked with real-byte counting, then the tree is walked for links; dest is removed on every refusal"
    - "download to <dest>.part, hash while streaming, rename only on a matching SHA-256; the part file is deleted on every failure (finally)"

key-files:
  created:
    - kicad_lib_manager/catalog/pcm_download.py
    - tests/test_pcm_download.py
    - tests/test_pcm_zip.py
  modified:
    - kicad_lib_manager/catalog/pcm_zip.py
    - kicad_lib_manager/catalog/pcm_ops.py
    - kicad_lib_manager/importer/package.py
    - tests/test_package_zip.py
    - tests/test_catalog_layering.py
    - tests/conftest.py

key-decisions:
  - "pcm_download was written complete in the tracer task (safe address, redirect handler, caps, cancel, per-cent progress), because a default opener without the redirect rule would have been an unsafe intermediate state; Task 3 added the tests that pin those rules"
  - "A top-level entry named like a code folder is refused whatever its letter case (Plugins/ is refused); library folders are matched exactly, so Symbols/ is left out with the warning, as KiCad reads only the exact names"
  - "stage_install gives extract_checked longest_base = max(staging base, final base) so the 259-character limit holds where the files are unpacked now and where they end up"
  - "A local write failure (disk full, missing folder) is catalog.download_write with its own text, not the offline answer"

requirements-completed: [CAT-10, CAT-11, CAT-02]

coverage:
  - id: D1
    description: "A package zip named by KiCad's list is downloaded through the real downloader (fake opener), checked against the published SHA-256 while it streams, unpacked into a staging tree by the real zip check and handed back by stage_install; progress ends at (size, size); no zip or part file is left"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_pcm_download.py#test_tracer_download_check_and_unpack"
        status: pass
    human_judgment: false
  - id: D2
    description: "A downloaded file whose SHA-256 differs is deleted and refused with the plain text; the comparison ignores letter case; stage_install leaves nothing in the staging folder"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_pcm_download.py#test_hash_mismatch_is_refused"
        status: pass
    human_judgment: false
  - id: D3
    description: "Unsafe addresses (http, IP literals, localhost, user name, port, no dot) are refused before any request; redirects are followed only to safe addresses, at most five; sizes above the cap or the Content-Length are refused and the part file deleted"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_pcm_download.py#test_unsafe_addresses_are_refused_before_any_request"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_download.py#test_redirects"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_download.py#test_the_redirect_limit_is_five"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_download.py#test_size_caps"
        status: pass
    human_judgment: false
  - id: D4
    description: "Cancel stops a download within one 256 KB chunk and leaves no file; progress goes out at most once per whole per cent (at most 101 calls for 1,000 chunks)"
    requirement: CAT-02
    verification:
      - kind: unit
        ref: "tests/test_pcm_download.py#test_cancel_stops_within_a_chunk"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_download.py#test_progress_once_per_whole_percent"
        status: pass
    human_judgment: false
  - id: D5
    description: "A zip is judged on its headers before any byte is written: hostile and KiCad-invalid names, links, duplicates, encryption, entry count, declared sizes, ratio and target path length each refuse the whole package and write nothing"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_pcm_zip.py#test_hostile_names_refuse_the_whole_package"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_zip.py#test_a_target_path_above_259_characters_refuses"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_zip.py#test_a_total_above_what_the_list_says_refuses"
        status: pass
    human_judgment: false
  - id: D6
    description: "Library packages only (D-48, amended D-43): plugins, colors, templates or scripts refuse the whole package with a pointer to KiCad's Plugin and Content Manager; every other top-level entry is left out and named in one catalog.zip_ignored warning; hostile names in left-out folders still refuse"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_pcm_zip.py#test_plugins_refuse_the_whole_package"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_zip.py#test_only_library_folders_are_unpacked"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_zip.py#test_every_other_top_level_entry_is_left_out"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_zip.py#test_hostile_name_in_a_left_out_folder_refuses"
        status: pass
    human_judgment: false
  - id: D7
    description: "catalog.pcm_download is a network module the commit path cannot import, starts no process, and the suite's default opener answers offline; the two zip rules are shared with importer.package, not copied"
    requirement: CAT-11
    verification:
      - kind: unit
        ref: "tests/test_catalog_layering.py#test_commit_path_cannot_reach_the_network"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_download.py#test_suite_has_no_network"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_zip.py#test_the_shared_rules_are_the_importers"
        status: pass
    human_judgment: false

duration: 25min
completed: 2026-11-30
status: complete
---

# Phase 17 Plan 30: Checked package download and unpack Summary

**A package zip named by KiCad's list now travels fake server -> download_package (SHA-256 while streaming, https and DNS hosts only, at most 5 redirects, size cap, Cancel per 256 KB chunk) -> inspect_zip (every header judged before a byte is written, library packages only) -> a staging tree, and no test can reach the network.**

## Performance

- **Duration:** about 25 min
- **Completed:** 2026-11-30
- **Tasks:** 3 (1 tracer, 2 auto), all `tdd="true"` in a `type: execute` plan
- **Files modified:** 9 (3 created, 6 modified)

## Accomplishments

- Tracer (D-38, D-47): `stage_install(plan)` defaults its fetch to `pcm_download.download_package`, passes `max_bytes = min(download_size * 105 // 100 + 64 KB, 600 MB)` (600 MB when the list gives no size), reports `progress(DOWNLOAD_STEP, done, total)` then `progress(CHECK_STEP, 0, 0)`, and returns a `Staged` tree; no `package.zip` or `.part` stays.
- The downloader (D-43, D-47): https address with a DNS host name checked before the first request and again on every redirect (`_SafeRedirect`, `max_redirections = 5`); a refused redirect or address is `catalog.download_address`, a sixth redirect `catalog.download_redirects`; no cookie or credential handler; Content-Length and the running total are held to `max_bytes`; the hex digest is compared without letter case; the part file is deleted in a `finally`.
- The zip rules (D-43 amended, D-48): `inspect_zip` refuses on headers alone; `extract_checked` counts the real bytes while writing, walks the result for links and removes `dest` on every refusal. `importer/package.py` now exports `hostile_reason` and `ratio_exceeded`, and `catalog.pcm_zip` uses them.
- `catalog.pcm_download` is in `NETWORK_MODULES` and `catalog.pcm_ops`'s ALLOWED entry; `catalog.pcm_zip` may import `importer.package`; the autouse `_no_package_network` fixture replaces `_default_opener` with one that raises `URLError`.

## Module surface as coded (for 17-33 and 17-34)

**`catalog/pcm_download.py`** (imports models only; ALLOWED ceiling models, fsutil): `CHUNK = 256 * 1024`, `TIMEOUT = 30.0`, `MAX_REDIRECTS = 5`, `MAX_BYTES = 600 * 1024 * 1024`, `safe_address(url) -> bool`, `_SafeRedirect`, `_build_opener(*handlers)`, `_default_opener(request, timeout)` (the seam the suite patches), `download_package(url, dest, *, sha256, max_bytes, progress=None, cancel=None, opener=None, timeout=TIMEOUT) -> Issue | None`. The opener seam: `opener(request, timeout)` returns a response with `status`, `headers`, `read(n)` and `close()` or raises; `progress(done, total)` gets total 0 when the server sends no Content-Length; `cancel` is a `threading.Event` or None. Each call looks `_default_opener` up at call time.

**Issue codes and texts (all ERROR):**

| Code | Text |
|------|------|
| `catalog.download_mismatch` | The downloaded file does not match the check value KiCad's list publishes for it. Nothing was installed. |
| `catalog.download_address` | The download address in KiCad's list is not a safe web address (https with a host name), so nothing was downloaded. |
| `catalog.download_redirects` | The download address in KiCad's list sends the request on too many times, so nothing was downloaded. |
| `catalog.download_too_large` | The download is larger than KiCad's list says, so it was stopped and deleted. |
| `catalog.download_offline` | The download could not reach the server. Check your internet connection, then try again. |
| `catalog.download_slow` | The server took too long to answer. Try again later. |
| `catalog.download_http` | The server answered with an error ({status}). Try again later. |
| `catalog.download_stopped` | The download was stopped. Nothing was installed. |
| `catalog.download_write` | The download could not be saved: {reason} |

**`catalog/pcm_zip.py`**: `MAX_MEMBERS = 20_000`, `MAX_MEMBER_BYTES = 400 MB`, `MAX_TOTAL_BYTES = 1536 MB`, `MAX_PATH = 259`, `ZipReport(members, kinds, declared_bytes, longest_path, ignored)`, `inspect_zip(zip_path, *, install_size=None, longest_base=0)`, `extract_checked(...)` (same signature as before), `Extracted(kinds, files, bytes, warnings)`, `NOT_LIBRARY_TEXT`. The total limit is `min(install_size * 11 // 10 + 1 MB, MAX_TOTAL_BYTES)`, or `MAX_TOTAL_BYTES` when the list gives no size. `longest_base` is the length of the path in front of `kind/rest`.

**Zip Issue codes:** `catalog.zip_refused` (text `This package holds a file named '<name>', which is <reason>, so nothing of it was unpacked.`, or a plain count, size or path-length text, or `The downloaded package was refused (<reason>), so nothing was added.` for an unreadable zip), `catalog.zip_not_library` (the plugins text, naming KiCad's Plugin and Content Manager), `catalog.zip_ignored` (WARNING, `Left out of the package because KiCad does not read it: a, b, c, d, e and 2 more.`, first 5 names sorted).

**`pcm_ops`**: `DOWNLOAD_STEP = "download"`, `CHECK_STEP = "check"`; `stage_install(plan, *, fetch=None, progress=None, cancel=None)` with `progress(step, done, total)`. For 17-33 (reinstall) and 17-34 (the job strip) call it with the same `cancel` Event; a `Staged.warnings` tuple carries the `catalog.zip_ignored` warning.

## Task Commits

1. **Task 1: tracer, the downloader and stage_install's default fetch** - `b193ba1` (feat)
2. **Task 2: zip rules, shared importer helpers** - `190cbd6` (feat)
3. **Task 3: download rules pinned by tests** - `e20f003` (test)

**Plan metadata:** the docs commit that holds this file, STATE.md and ROADMAP.md.

## Files Created/Modified

- `kicad_lib_manager/catalog/pcm_download.py` - the streaming, hashed, capped, cancellable https download
- `kicad_lib_manager/catalog/pcm_zip.py` - inspect_zip and the full extract_checked
- `kicad_lib_manager/catalog/pcm_ops.py` - default fetch, step names, longest_base
- `kicad_lib_manager/importer/package.py` - `hostile_reason` and `ratio_exceeded` public
- `tests/test_pcm_download.py`, `tests/test_pcm_zip.py` - tracer and rule tests (fake opener, a fake HTTPS handler under the real redirect handler)
- `tests/test_package_zip.py`, `tests/test_catalog_layering.py`, `tests/conftest.py` - renamed calls, layering entries, the no-network guard

## Decisions Made

See `key-decisions` above.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical] A local write failure is not "offline"**
- **Found during:** Task 1 (downloader)
- **Issue:** The plan maps `OSError` to `catalog.download_offline`; a full disk or a missing folder would tell the user to check their internet connection.
- **Fix:** Network and read errors keep the offline answer; failures opening, writing or renaming the part file give `catalog.download_write` with the system reason.
- **Files modified:** `kicad_lib_manager/catalog/pcm_download.py`, test `test_a_destination_that_cannot_be_written_is_a_plain_answer`
- **Committed in:** `b193ba1`, `e20f003`

**2. [Rule 2 - Missing critical] A file named like a code folder, and a case variant, refuse the package**
- **Found during:** Task 2 (zip rules)
- **Issue:** The plan names the code folders; matching them only in lower case would let `Plugins/` through as a "left out" folder.
- **Fix:** The code-folder test compares letter case-insensitively; library folders keep an exact match.
- **Files modified:** `kicad_lib_manager/catalog/pcm_zip.py`, test `test_plugins_refuse_the_whole_package[Plugins]`
- **Committed in:** `190cbd6`

### Execution notes

1. **[Plan fidelity] The downloader was written complete in Task 1.** The plan split the address, redirect, cap and cancel rules into Task 3; a default opener without the redirect handler would have been an unsafe intermediate state, so Task 1 shipped all of it and Task 3 added the tests. They passed on the first run; the checks were confirmed non-vacuous (refusal codes, `net.seen`, read counts and an empty destination folder are asserted in each).
2. **[Process] No separate failing-test commits.** As in 17-28, the plan is `type: execute`; each task is one commit with its tests (Task 3 is a test-only commit).
3. **[Scope] stage_install's path-length base.** The plan did not say what `longest_base` stage_install passes; it passes the larger of the staging path and the final `<3rdparty>/<kind>/<id>/` path so the limit holds in both places.
4. **[Scope] The quick full suite was not run by me** (the orchestrator keeps the post-wave gate). The three plan commands plus `test_importer_layering`, `test_corpus_audit`, `test_custom_literals`, `test_catalog_validate` and `test_kicad_pcm` pass (460 passed).

**Total deviations:** 2 auto-fixed (both Rule 2), 4 execution notes. **Impact:** none on the plan's behaviour or artifacts.

## Issues Encountered

A first edit script wrote `pcm_ops.py` and `pcm_zip.py` with CRLF line endings (`Path.write_text` on Windows); caught from the diff stat before any commit and converted back to LF.

## Known Stubs

None.

## Threat Flags

None. The new network surface (the package download) is the one in the plan's threat model (T-17-81 to T-17-88); every row has a test.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

17-31 and later can call `pcm_ops.stage_install(plan, progress=..., cancel=...)` with no fetch and get the real download; the dialog plans map the Issue codes above to their pages. `CLAUDE.md` is untouched (no behaviour the owner sees yet).

## TDD Gate Compliance

The tasks carry `tdd="true"` but the plan is `type: execute`, so no plan-level gate applies; no separate `test(17-30)` RED commit exists before the Task 1 and Task 2 code (the Task 3 commit is test-only).

## Self-Check: PASSED

- Files created exist: `pcm_download.py`, `tests/test_pcm_download.py`, `tests/test_pcm_zip.py`
- Commits `b193ba1`, `190cbd6`, `e20f003` are on `main`
- Plan automated commands pass; acceptance greps print the expected counts (1, 1, 1, 1, at least 1, 1, 1)

---
*Phase: 17-library-catalog*
*Completed: 2026-11-30*
