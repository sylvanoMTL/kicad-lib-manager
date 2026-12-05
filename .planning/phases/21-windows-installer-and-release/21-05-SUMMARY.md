---
phase: 21-windows-installer-and-release
plan: 05
subsystem: packaging
tags: [release-check, github-api, help-menu, start-notice, conftest-guard, urllib]

requires:
  - phase: 21-windows-installer-and-release
    provides: "21-01: _version.__version__; 21-04: the start-check seam (daemon thread, sequence number, closeEvent stop) and the autouse guards"
provides:
  - "kicad_lib_manager/release_check.py: OWNER, REPO, API_URL, MAX_BYTES, TIMEOUT, Release(version, tag).text/.page, parse_version, latest_release(*, opener, timeout), newer_than(current, release), available_line, menu_text, _default_opener"
  - "MainWindow._act_download_version (hidden Help item), _start_release_check, _on_release_check_done, _on_release_check_failed, _on_download_version, _stop_release_check (background task release-check)"
  - "autouse conftest guard _no_release_network"
affects: [21-10, 21-11, 21-12]

plan_head_before: bd1b5c7957969bd89937e389a2c186553e6f3f4d
plan_head_after: a7e73e088367fe818b549f216d5f982e70818042

actuals:
  tokens: 40000
  tasks: 2
  commits: 3

tech-stack:
  added: []
  patterns:
    - "the release check follows the Git check's seam: daemon thread, sequence number, answer dropped when stale or closing, cancelled in closeEvent, the module functions looked up at call time"
    - "an untrusted GitHub answer is accepted only as a checked tag; the page address is built from OWNER, REPO and that tag"
    - "a network module registered in test_catalog_layering.NETWORK_MODULES by its bare key so the commit path cannot import it"

key-files:
  created:
    - kicad_lib_manager/release_check.py
    - tests/test_release_check.py
    - tests/test_main_window_release.py
  modified:
    - kicad_lib_manager/main_window.py
    - tests/conftest.py
    - tests/test_menu_regroup.py
    - tests/test_layering.py
    - tests/test_catalog_layering.py
    - tests/README.md
    - CLAUDE.md

key-decisions:
  - "Only a strictly newer stable release counts; every other answer (same or older, malformed tag, non-200, oversized, non-JSON, timeout, offline) is silent: no log line, no dialog"
  - "The Help item opens the release page built from the validated tag, never an address from the answer; nothing is downloaded or installed"
  - "The item exists hidden from the start so the layout, mnemonics (U, V, A) and the CLAUDE.md Menu Bar block list it"

requirements-completed: [PKG-06]

coverage:
  - id: D1
    description: "A newer stable release gives one info line and a visible Help item `Download Version X.Y.Z...` that opens the page built from the tag; no dialog"
    requirement: PKG-06
    verification:
      - kind: unit
        ref: "tests/test_main_window_release.py#test_newer_release_shows_the_line_and_the_item"
        status: pass
    human_judgment: false
  - id: D2
    description: "The same or an older release, offline, a slow lookup and an answer after close show nothing and never block the window"
    requirement: PKG-06
    verification:
      - kind: unit
        ref: "tests/test_main_window_release.py#test_same_or_older_release_shows_nothing"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_release.py#test_offline_shows_nothing"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_release.py#test_the_check_never_blocks_the_window"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_release.py#test_an_answer_after_close_is_dropped"
        status: pass
    human_judgment: false
  - id: D3
    description: "Every answer GitHub can give is handled: numeric version compare, non-200, oversized, bad bodies, draft and prerelease, hostile tags, network failures, no credentials in the request, redirects only inside the API host, the answer's own page address never used"
    requirement: PKG-06
    verification:
      - kind: unit
        ref: "tests/test_release_check.py"
        status: pass
    human_judgment: false
  - id: D4
    description: "The Help item sits between User Guide and About, with mnemonic V, hidden at start, listed in the CLAUDE.md Menu Bar block; the module is a Qt-free stdlib leaf and a network module the commit path cannot reach"
    requirement: PKG-06
    verification:
      - kind: unit
        ref: "tests/test_menu_regroup.py#test_menu_layout_is_the_ui_spec_layout"
        status: pass
      - kind: unit
        ref: "tests/test_menu_regroup.py#test_download_item_starts_hidden"
        status: pass
      - kind: unit
        ref: "tests/test_menu_regroup.py#test_claude_md_menu_bar_block_is_the_layout"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_layering.py#test_commit_path_cannot_reach_the_network"
        status: pass
    human_judgment: false
  - id: D5
    description: "The real request to api.github.com once a release exists (no test reaches the network) and the real browser opening the page"
    requirement: PKG-06
    verification: []
    human_judgment: true
    rationale: "Needs a published newer release and a real network; the owner sees it at the release steps of plans 21-11 and 21-12"

duration: 35 min
completed: 2026-12-05
status: complete
---

# Phase 21 Plan 05: Release check Summary

**At each start the app asks GitHub once, off the GUI thread, for the latest stable release; a strictly newer one gives one log line and a Help item `Download Version X.Y.Z...` that opens its page in the browser, and every other answer is silent**

## Performance

- **Duration:** 35 min
- **Started:** 2026-12-05T18:20:00Z
- **Completed:** 2026-12-05T18:57:00Z
- **Tasks:** 2
- **Files modified:** 10 (3 created, 7 modified)

## Accomplishments

- The request (`release_check.latest_release`): `GET https://api.github.com/repos/sylvanoMTL/kicad-lib-manager/releases/latest` with exactly three headers (`Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2022-11-28`, `User-Agent: kicad-lib-manager`), 10 s timeout, redirects followed only inside `https://api.github.com/`, at most 256 KB + 1 bytes read, no token, cookie or personal detail. Every failure answers None; the module logs and prints nothing.
- The accepted answer: status 200, a JSON object with `draft` and `prerelease` exactly `False` and a `tag_name` string that fullmatches `v?N.N.N` (1 to 4 digits each) after `strip()`. The `Release` keeps the tuple and the stripped tag; `page` is `https://github.com/sylvanoMTL/kicad-lib-manager/releases/tag/<tag>`, never the address in the answer. `newer_than(current, release)` compares the tuples, so 3.10.0 is newer than 3.9.0; an unreadable running version is never older.
- The texts: log line (info) `KiCad Library Manager X.Y.Z is available on GitHub. Help > Download Version X.Y.Z... opens its page.`; Help item `Download &Version X.Y.Z...` (mnemonic V), created hidden as `Download &Version...` with the tooltip and status tip `Open the GitHub page of the newer version of KiCad Library Manager in your browser`, visible only after a newer release is found.
- `MainWindow` starts the lookup at the end of the constructor, after the Git check (`_start_release_check`, task `release-check`); the answer is dropped when stale or while closing; `_stop_release_check` runs in `closeEvent` beside `_stop_git_check`; a failed lookup logs nothing and opens no dialog; `_on_download_version` calls `QDesktopServices.openUrl(QUrl(release.page))`.
- Menu rows: LAYOUT holds `Help > Download Version...` between User Guide and the separator (28 entries), MNEMONICS `"Help": ["U", "V", "A"]`, ENABLED_DURING_SCAN holds it, and CLAUDE.md's Menu Bar bullet reads `- **Help**: User Guide, Download Version..., About`.
- Guards and layering: autouse `_no_release_network` makes `release_check._default_opener` raise `URLError` in every test; `release_check` is in `ALLOWED` (stdlib only, no Qt) and in `NETWORK_MODULES`, and `test_commit_path_cannot_reach_the_network` now also asserts every network module exists in the import graph.
- Tests added: 5 window tests (6 cases) in `tests/test_main_window_release.py`, 57 cases in `tests/test_release_check.py`, 1 in `tests/test_menu_regroup.py`.

## Task Commits

1. **Task 1 RED: failing window and menu tests, placeholder module** - `5978bc6` (test)
2. **Task 1 GREEN: the lookup, the check, the Help item, the guard, the menu rows** - `9d1c405` (feat)
3. **Task 2: module tests and layering registration** - `a7e73e0` (test)

**Plan metadata:** the docs commit that holds this SUMMARY, STATE.md, ROADMAP.md, REQUIREMENTS.md and `.planning/state.json` (plain `git commit`).

## TDD Notes

- Task 1 was run red first: with a placeholder `release_check.py` that answers nothing, 10 tests failed (`6` window tests and `3` menu tests on missing `_act_download_version` / `_release_check` attributes or the layout and mnemonic assertions, plus the scan-state test); 16 passed. The failures are the absence of the planned behavior, not a collection or import error. The window tests fail on `AttributeError` for the not yet existing attributes rather than on a value assertion; that is the nearest the placeholder module allowed. No `gsd_run check tdd-red-evidence` record was made (the plan is `type: execute`, not `type: tdd`).
- Task 2's module tests were written after Task 1's module existed and pass against it, as the plan says ("each must pass against Task 1's module"); there is no separate red run for them. The layering rows are covered by the existing parametrized and reach tests, which pass after the rows are added.

## Files Created/Modified

- `kicad_lib_manager/release_check.py` - the lookup (LF)
- `kicad_lib_manager/main_window.py` - import, item, attributes, check methods, constructor call, closeEvent (CRLF kept: 4599 of 4599 lines)
- `tests/conftest.py`, `tests/test_layering.py`, `tests/README.md`, `CLAUDE.md` - guard, layering, docs (CRLF kept)
- `tests/test_menu_regroup.py`, `tests/test_catalog_layering.py`, `tests/test_release_check.py`, `tests/test_main_window_release.py` - tests (LF)

## Decisions Made

- The GUI Behavior text for the item is left to plan 21-10, as the plan says; only the Menu Bar bullet changed here.
- The release check never starts again at Rescan or a folder switch: one call, at the end of the constructor.

## Deviations from Plan

**1. [Rule 1 - Bug] ENABLED_DURING_SCAN row cannot hold for a hidden action**
- **Found during:** Task 1
- **Issue:** Qt reports a hidden `QAction` as not enabled, so `test_scan_running_disables_exactly_the_ui_spec_set` saw `Help > Download Version...` in the disabled set while it is hidden. The plan's row (enabled during a scan) is right for the item once shown.
- **Fix:** a `HIDDEN_AT_START` constant in `tests/test_menu_regroup.py`; the scan-state test asserts the item is hidden, then shows it before measuring, so the test still proves a scan never disables it. The plan's ENABLED_DURING_SCAN row stands.
- **Also:** `test_menu_layout_is_the_ui_spec_layout` had a hard-coded `len(LAYOUT) == 27` (and a comment); both became 28.
- **Files modified:** `tests/test_menu_regroup.py`
- **Commit:** `9d1c405`

**2. [Rule 3 - Blocking] Placeholder module in the RED commit**
- **Found during:** Task 1 RED
- **Issue:** the window tests import `release_check` at the top; without a module they would fail at collection (an invalid RED).
- **Fix:** the RED commit carries a placeholder `release_check.py` with the final signatures that answers nothing; the GREEN commit replaces it.
- **Commit:** `5978bc6`

**Total deviations:** 2 auto-fixed (1 test-state bug, 1 blocking). **Impact:** none on behavior; the plan's rows and texts are as written.

## Issues Encountered

- Quick gate before the SUMMARY commit: 6582 passed, 4 skipped in 122.5 s (the skips are the three symlink-privilege ones and the real-KiCad-config one, within the budget of 10). No timing test stopped it.
- Line endings were checked by counting `\r\n` against `\n` in Python (the `grep -c $'\r'` form is unreliable in this Git Bash): main_window.py 4599/4599, tests/conftest.py 954/954, CLAUDE.md 158/158, tests/test_layering.py 127/127, tests/README.md 261/261; the new and LF files hold no CR.

## Known Stubs

None.

## Threat Flags

None. T-21-15 to T-21-20 are mitigated as planned: tag fullmatch and type checks (`test_hostile_tag_is_ignored`, `test_bad_bodies_are_refused`), page built from the tag (`test_the_answer_page_is_never_used` and the window test's `openUrl` assertion), 256 KB cap and 10 s timeout on a daemon thread, three fixed headers and redirects inside the API host (`test_request_carries_no_credentials`, `test_redirects_stay_on_the_api_host`), the autouse `_no_release_network` guard, and a module that only reads metadata.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 21-10 writes the GUI Behavior text and User Guide sentence for the item; the line and item texts above are the ones to quote.
- The first real answer needs a published release of `sylvanoMTL/kicad-lib-manager` newer than the installed version; until then the check finds nothing and says nothing (also when the repository has no release, which GitHub answers with 404).

## Self-Check: PASSED

- Files exist: release_check.py, test_release_check.py, test_main_window_release.py, and the seven modified files.
- Commits `5978bc6`, `9d1c405` and `a7e73e0` are ancestors of HEAD.
- Acceptance greps: 5, 4, 1, 1, 1, 1 and 0 (the print and logging count) for Task 1; 7, 1, 1 and 1 for Task 2.
