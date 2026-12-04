---
phase: 19-menu-regroup
plan: 01
subsystem: kicad-settings
tags: [path-variables, refusal-sentences, pin-step, catalog-names, qt-free]

requires:
  - phase: 17-library-catalog
    provides: catalog manifest.path_vars rules and catalog.names.display_name
provides:
  - plain refusal sentences of the KiCad path-variable step (five refusals plus the two unreadable-file ones), one definition each
  - _read_config(config_file, consequence=PATH_VARS_CONSEQUENCE) with a caller-supplied consequence clause
  - PIN_CONSEQUENCE so the Pin step keeps truthful sentences
  - PathVarRows and path_var_rows(repo_root, *, config_base, extra_vars), the read-only rows helper
  - catalog.names.path_var_owners(root, mf, *, curated), variable to (catalog name, ThirdParty folder)
affects: [19-02, 19-03, 19-04, 19-05, 19-06, 19-07, 19-08]

actuals:
  tokens: 6700
  tasks: 3
  commits: 6
plan_head_before: 99b3aeb34dc0ae92ff9fca704bdac85afbb4145c
plan_head_after: 2ef09f978adc1c9dfde323fd31f8cacf5a0913cc

tech-stack:
  added: []
  patterns:
    - "A refusal sentence has one definition in library_scanner.py; the log line and the dialog repeat it"
    - "The consequence clause of a shared reader is supplied by its caller"

key-files:
  created: []
  modified:
    - kicad_lib_manager/library_scanner.py
    - kicad_lib_manager/kicad_setup.py
    - kicad_lib_manager/catalog/names.py
    - tests/test_kicad_config.py
    - tests/test_kicad_setup.py
    - tests/test_catalog_path_vars.py
    - tests/test_catalog_names.py
    - tests/test_main_window.py
    - tests/test_main_window_project.py

key-decisions:
  - "The seven refusal lines end with a consequence the caller supplies: the path-variable step says the path variables were not changed, the Pin step says the Atomic libraries were not pinned in KiCad (UI-SPEC Amendment 1)"
  - "fs.read_failed and fs.bad_encoding of KiCad's settings file are rewritten inside _read_config only; fsutil.read_source and every other caller keep their texts"
  - "The worktree refusal still runs only after the nothing-to-change return, so a worktree whose variables already match shows no refusal"
  - "path_var_rows never applies the worktree check: reading is never refused"

patterns-established:
  - "Read-only rows helper next to the writer, built from the same two not-found helpers and the same reader, so its refusal equals the writer's for the same file"

requirements-completed: [MENU-01]

duration: 9min
completed: 2026-12-04
status: complete
---

# Phase 19 Plan 01: Plain path-variable refusals and read-only rows helpers Summary

**Seven refusal sentences of the KiCad path-variable step rewritten in plain words with a caller-supplied consequence (the Pin step keeps its own), plus the Qt-free `path_var_rows` and `path_var_owners` helpers the Settings item and its dialog need.**

## Performance

- **Duration:** 9 min
- **Started:** 2026-12-04T13:32:26Z
- **Completed:** 2026-12-04T13:41:00Z
- **Tasks:** 3 (1 tracer, 2 auto; all TDD)
- **Files modified:** 9

## Accomplishments

- The sentences as coded (path-variable step default consequence `the path variables were not changed`):
  - `config.dir_not_found` (warning): `KiCad's settings were not found, so the path variables were not changed. Start KiCad once, close it, then try again.`
  - `config.not_found` (warning): `KiCad's settings file was not found, so the path variables were not changed. Start KiCad {version} once, close it, then try again.` ({version} is the newest settings folder name)
  - `config.bad_json` (error): `KiCad's settings file cannot be read (it may be damaged near line {line}), so the path variables were not changed.`
  - `config.bad_shape` (error): `KiCad's settings file has an unexpected layout, so the path variables were not changed.`
  - `config.worktree_refused` (warning): `This library folder ({folder}) is a second working copy of the library, so the path variables were not changed. Open the main copy of the library instead (Settings > Library Folder > Open Library Collection...).`
  - `fs.read_failed` (error, from `_read_config` only): `KiCad's settings file could not be read, so the path variables were not changed. Close any program that has it open, then try again.`
  - `fs.bad_encoding` (error, from `_read_config` only): `KiCad's settings file is not plain text (it may be damaged), so the path variables were not changed.`
- Pin consequence: `PIN_CONSEQUENCE = "the Atomic libraries were not pinned in KiCad"` is passed at the two `_read_config` calls of `sync_kicad_chooser`, so a damaged or oddly laid out settings file in the Pin step reads `..., so the Atomic libraries were not pinned in KiCad.` and never names path variables. The Pin step's own `chooser.*` texts are unchanged.
- `PathVarRows` (frozen dataclass): `config_file: Path`, `rows: tuple[(variable, current value or None, wanted value), ...]` in the order of `_desired_path_vars` (KICAD_LIB_GITHUB, CUSTOM_3DMODEL_DIR, then catalog variables by name), and a `changes` property listing the rows whose current value differs (the shape `confirm(changes)` receives). `path_var_rows(...)` returns it, or the very `Issue` `sync_kicad_path_vars` gives for the same file (same two helpers `_dir_not_found_issue` / `_config_not_found_issue`, same `_read_config`). It writes, backs up, logs and asks nothing.
- `catalog.names.path_var_owners(root, mf, *, curated=None)` returns `{variable: (catalog name, "<root>/ThirdParty/<id>")}` with forward slashes; it calls `manifest.path_vars(root, [entry])` per entry in id order, so its keys always equal the keys of `manifest.path_vars(root, mf.libraries)` and refused names are left out.
- Worktree caveat (19-RESEARCH): `_path_var_refusal` still runs only after the `if not set_issues` return, so a worktree whose variables already match shows no refusal. `_path_var_refusal` lost its unused third parameter (both callers updated).
- Outcome lines of the question stay verbatim (`config.var_set`, `config.var_ok`, `config.declined`, `config.backed_up`, `config.written`, ...).

## Task Commits

1. **Task 1 (tracer): the seven plain sentences** - `7e280e7` (test, RED), `7e33880` (feat)
2. **Task 2: path_var_rows** - `eff7127` (test, RED), `633d033` (feat)
3. **Task 3: path_var_owners** - `a37c44a` (test, RED), `2ef09f9` (feat)

**Plan metadata:** committed after this file (docs: complete plan)

## Files Created/Modified

- `kicad_lib_manager/library_scanner.py` - the plain sentences, `PATH_VARS_CONSEQUENCE`, `_dir_not_found_issue`, `_config_not_found_issue`, `_read_config(..., consequence=)`, `PathVarRows`, `path_var_rows`
- `kicad_lib_manager/kicad_setup.py` - `PIN_CONSEQUENCE` at the two `_read_config` calls of `sync_kicad_chooser`
- `kicad_lib_manager/catalog/names.py` - `path_var_owners`
- `tests/test_kicad_config.py` - the five pinned sentences, `test_unreadable_settings_file_is_said_plainly`, `test_refusal_sentences_name_no_file_or_variable` (seven sentences, none names the file, `environment.vars`, `KICAD_LIB_GITHUB`, `config` or `Generate again`)
- `tests/test_kicad_setup.py` - the Pin step's bad_json and bad_shape end with the pin consequence and name no path variables
- `tests/test_catalog_path_vars.py` - the three `path_var_rows` tests
- `tests/test_catalog_names.py` - the two `path_var_owners` tests
- `tests/test_main_window.py`, `tests/test_main_window_project.py` - log lines found by the new words

## Decisions Made

Followed the plan and UI-SPEC Amendment 1 as specified; the four decisions are in the frontmatter.

## Deviations from Plan

None - plan executed exactly as written.

CRLF kept in library_scanner.py, kicad_setup.py, tests/test_kicad_config.py, tests/test_kicad_setup.py and tests/test_main_window.py (CR count equals line count); LF kept in catalog/names.py and the three LF test files. One cosmetic choice: the `_read_config` signature is on one line so the plan's acceptance grep matches it.

## Issues Encountered

None.

## Verification

- Task chain: `tests/test_kicad_config.py tests/test_kicad_setup.py tests/test_catalog_path_vars.py tests/test_checkout_check.py tests/test_layering.py` 146 passed; `tests/test_main_window.py tests/test_main_window_project.py` 185 passed; `tests/test_catalog_names.py tests/test_catalog_path_vars.py tests/test_layering.py` 61 passed.
- Quick gate `pytest -x -q`: 6251 passed, 4 skipped (symlink privilege on this OS, 43 corpus deselected).
- Every acceptance grep of the three tasks was run and matches its EXPECT; prepublish scan clean before every commit.

## Known Stubs

None.

## Threat Flags

None - no new endpoint, auth path or file access; the helpers only read KiCad's settings file through the existing reader.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

The Settings > KiCad Path Variables... item (a later Phase 19 plan) can build its Error and Already-right variants on `path_var_rows`, repeat the log sentences in its dialog, and name catalog variables with `path_var_owners`. No blockers.

## Self-Check: PASSED

---
*Phase: 19-menu-regroup*
*Completed: 2026-12-04*
