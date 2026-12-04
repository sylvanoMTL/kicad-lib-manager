---
phase: 19-menu-regroup
plan: 04
subsystem: ui
tags: [pyside6, path-variables, dialog-seam, test-fixtures, tdd]

requires:
  - phase: 19-menu-regroup
    provides: 19-01 path_var_owners, 19-02 PathVarsDialog and the conftest guard, 19-03 the Settings item that asks the question on demand
provides:
  - MainWindow._ask_path_var_changes builds the Now / After PathVarsDialog (question variant) for every caller that asks with KiCad closed
  - MainWindow._exec_path_var_dialog(dialog) -> bool, the one overridable seam (window-modal exec, returns dialog.changed())
  - _root_posix, _kicad_settings_file_text and _catalog_var_owners as the dialog's data sources
  - tests/path_var_seam.py (PathVarCall, is_yes, install), wired into the fixtures of eleven test files
affects: [19-05, 19-06, 19-07, 19-08]

actuals:
  tokens: 8600
  tasks: 3
  commits: 4
plan_head_before: c1a4a5995d46bf297539c6c8542a40ff0137bb1e
plan_head_after: cd999c4fcbf0589d7dcac6ba665c6e6e5d641d75

tech-stack:
  added: []
  patterns:
    - "One overridable seam per modal question: the window method is the only place that runs exec(), tests replace it through a shared helper that records what the dialog showed"
    - "The helper answers yes only for True, ConfirmAnswer.WRITE or QMessageBox.StandardButton.Yes, so a fixture reuses the answer it gave the old box"

key-files:
  created:
    - tests/path_var_seam.py
  modified:
    - kicad_lib_manager/main_window.py
    - tests/test_main_window.py
    - tests/test_main_window_root.py
    - tests/test_main_window_project.py
    - tests/test_main_window_catalog_jobs.py
    - tests/test_main_window_import.py
    - tests/test_main_window_migration.py
    - tests/test_main_window_chooser.py
    - tests/test_main_window_addons.py
    - tests/test_checkout_warning.py
    - tests/test_main_window_catalog.py

key-decisions:
  - "The dialog's parent is `self._question_parent or self`: it opens over the window the step started from while that window exists and over the main window once it was closed (_live_origin, WR-01)"
  - "The folder line is the library folder with forward slashes (_root_posix), the form of the table's After values"
  - "_catalog_vars() stays the unfiltered row source; _catalog_var_owners() only names the libraries for the dialog's copy"
  - "PathVarCall carries two extra fields beside the planned ones (folder, keep_is_default) because the dialog is deleted after the step and a test cannot read its widgets later"

patterns-established:
  - "Seam recorder reads every dialog field at show time (PathVarCall), never after the window has deleted the dialog"

requirements-completed: []

coverage:
  - id: D1
    description: "Generate Tables' path-variable offer with KiCad closed shows the Now / After dialog over its window; the folder line, the rows (only the ones that change) and the settings-file line come from the window"
    requirement: MENU-01
    verification:
      - kind: unit
        ref: "tests/test_main_window.py#test_generate_confirmed_shows_old_and_new_values"
        status: pass
      - kind: unit
        ref: "tests/test_main_window.py#test_path_var_dialog_names_the_settings_file"
        status: pass
    human_judgment: false
  - id: D2
    description: "A No (declined dialog) writes nothing: settings bytes, backup folder and the `change declined` log line are as before; the step ends also when the dialog raises or the origin was deleted"
    requirement: MENU-01
    verification:
      - kind: unit
        ref: "tests/test_main_window.py#test_generate_declined_leaves_kicad_config_untouched"
        status: pass
      - kind: unit
        ref: "tests/test_main_window.py#test_path_variable_step_ends_when_its_question_raises"
        status: pass
      - kind: unit
        ref: "tests/test_main_window.py#test_deleted_origin_sends_the_question_to_the_main_window"
        status: pass
    human_judgment: false
  - id: D3
    description: "The folder-switch offer, Generate from another window, Install Part and the catalog Add / Reinstall offer and Set Path Variables... button all reach the same dialog over the right window; a catalog offer names its library and ThirdParty folder, never this folder"
    requirement: MENU-01
    verification:
      - kind: unit
        ref: "tests/test_main_window_root.py#test_offer_after_switch_when_values_differ"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_project.py#test_generate_passes_its_window_to_the_path_variable_step"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_import.py#test_tables_new_library_declined_keeps_kicad_config"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_catalog_jobs.py#test_path_variable_question_after_add"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_catalog_jobs.py#test_set_path_variables_asks_over_the_catalog_window"
        status: pass
    human_judgment: false
  - id: D4
    description: "The catalog's finishing state spans the dialog and ends after it"
    requirement: MENU-01
    verification:
      - kind: unit
        ref: "tests/test_main_window_catalog_jobs.py#test_finishing_state_spans_rescan_and_question"
        status: pass
    human_judgment: false
  - id: D5
    description: "No test opens the real dialog: the quick run of 6285 tests passes with the dialog recorded, never shown"
    requirement: MENU-01
    verification:
      - kind: unit
        ref: "env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider"
        status: pass
    human_judgment: false
  - id: D6
    description: "How the real window-modal dialog looks and behaves beside the User Guide (the real exec path is not run by any test in this plan; 19-05 adds the real-dialog check)"
    verification: []
    human_judgment: true
    rationale: "_exec_path_var_dialog itself is replaced in every test; its window-modal exec is covered by the 19-05 real-dialog test and the owner's UAT"

duration: 25min
completed: 2026-12-04
status: complete
---

# Phase 19 Plan 04: Path-variable question wired to the Now / After dialog Summary

**Every path-variable question asked with KiCad closed (folder switch, Generate Tables, Install Part, catalog Add / Reinstall, Set Path Variables...) now shows the one PathVarsDialog through a single overridable `_exec_path_var_dialog` seam, with a shared test helper that replaced `_question` as the seam in eleven test files.**

## Performance

- **Duration:** about 25 min
- **Completed:** 2026-12-04
- **Tasks:** 3 (1 tracer, 2 auto; all TDD)
- **Files modified:** 12 (1 created, 11 changed)

## Accomplishments

- **The seam:** `MainWindow._exec_path_var_dialog(dialog) -> bool` sets the dialog window-modal, runs `exec()` and returns `dialog.changed()` (True only after a click on Change Variables). Its docstring says it is the one seam tests replace.
- **The question:** `_ask_path_var_changes` still sends `names` (KiCad open) to the unchanged `_ask_kicad_open`; otherwise it builds `PathVarsDialog(changes, variant=QUESTION, folder=self._root_posix(), settings_file=self._kicad_settings_file_text(), libraries=self._catalog_var_owners(), parent=self._question_parent or self)`, hands it to the seam and `deleteLater()`s it in a `finally`. The old Yes/No box of this question is gone; `_question` stays only for the Pin confirm, and the three `_PATH_VAR_*` sentences stay for the KiCad-open box.
- **Data sources:** `_root_posix()` (forward slashes), `_kicad_settings_file_text()` (the newest `kicad_common.json` via `find_kicad_config_dir(CHECKOUT_CONFIG_BASE)`, empty when none), `_catalog_var_owners()` (`catalog_names.path_var_owners`, `{}` on a manifest Issue).
- **Unchanged by design:** `_confirm_path_var_changes`, `_on_path_var_check` (WR-01 except block), `_end_path_var_step`, `_live_origin`, so the outcome lines (`change declined`, `will offer the change again`, the `KiCad path '{var}' set to` lines), the catalog's finishing state and the origin rules keep their code.
- **Test helper:** `tests/path_var_seam.py` with `PathVarCall`, `is_yes` and `install(monkeypatch, record, answer)`. Callers and the test that covers each: folder switch (`tests/test_main_window_root.py`), Generate Tables (`tests/test_main_window.py`, `tests/test_main_window_project.py`), Install Part (`tests/test_main_window_import.py`, title asserted), catalog Add / Reinstall and the Set Path Variables... button (`tests/test_main_window_catalog_jobs.py`).
- **Fixtures rewired:** the seam is installed in test_main_window, _root, _project, _catalog_jobs, _import, _migration, _chooser (the Pin confirm still uses its `_question` fake), _addons, test_checkout_warning, and the two tests in _addons and _catalog that must show no popup at all also replace `_exec_path_var_dialog`.

## Task Commits

1. **Task 1 (tracer): Generate Tables' offer through the seam** - `d19d4f7` (test, RED, with the seam method and helper), `77d16f0` (feat, GREEN)
2. **Task 2: folder-switch, project-origin and catalog callers** - `a733a16` (test)
3. **Task 3: remaining fixtures and the quick run** - `cd999c4` (test)

The tracer's verify (`tests/test_main_window.py` + `tests/test_path_vars_dialog.py`, 109 tests) passed end to end at GREEN before the expansion tasks.

## TDD Gate Compliance

- **RED of Task 1:** `d19d4f7` holds the tests, the helper and the seam method (not yet called). 5 of the 6 target tests failed on their assertions (`'tuple' object has no attribute 'window'` / `title` / `parent` because the old `_question` still answered, `[] == [<MainWindow>]` for the dialog parent, and `0 == 1` calls for the raising dialog); `test_generate_declined_leaves_kicad_config_untouched` passed by design (it counts one recorded call and reads the bytes, which both forms satisfy). A first attempt would have errored in the fixture (`monkeypatch.setattr` on a missing attribute), so the seam method went into the RED commit, as 19-02 did with its skeleton.
- **Tasks 2 and 3:** no separate RED. The production change was complete after Task 1, so these tasks rewired fixtures and assertions onto it; the plan's "RED" for them (helper installed, old-text assertions failing) was already the state after Task 1 for the files that read the old question text, and the rewrites were run green file by file.
- The machine classifier `gsd_run check tdd-red-evidence` was not run: pytest console output is not one of its supported report formats (same as 19-02).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] The recorder must read the dialog at show time, so PathVarCall has two more fields**
- **Found during:** Task 1
- **Issue:** the window calls `dialog.deleteLater()` after the step, and the tests settle the event loop before they assert, so `call.dialog.folder_text()` and `call.dialog.keep_button().isDefault()` (planned reads) would hit a deleted Qt object.
- **Fix:** `PathVarCall` carries `folder` and `keep_is_default`, read in the recorder next to the planned fields. The `dialog` field stays as planned.
- **Files modified:** tests/path_var_seam.py, tests/test_main_window.py
- **Verification:** the Task 1 tests read `call.folder` and `call.keep_is_default`
- **Committed in:** d19d4f7

**2. [Rule 1 - Bug] The dialog's catalog consequence elides the library folder to 48 characters**
- **Found during:** Task 2
- **Issue:** the catalog-offer test could not look for the whole folder in `call.text`
- **Fix:** it asserts the lead, `ThirdParty/Acme` (the kept tail), the absence of `this folder`, and `call.folder` / `call.rows` for the full values
- **Files modified:** tests/test_main_window_catalog_jobs.py
- **Committed in:** a733a16

**Total deviations:** 2 auto-fixed (1 blocking, 1 bug in test expectations). **Impact:** none on the delivered code; both are test-side. No fixture outside the plan's list needed the seam (no `opened a real path-variables dialog` failure in the quick run).

## Issues Encountered

None open. The quick gate `pytest -x -q` is green: 6285 passed, 4 skipped (3 Windows symlink-privilege skips and the real-KiCad-config corpus test; the skip budget is 10), 43 corpus tests deselected. `tests/test_startup.py` and `tests/test_scratch_root.py` needed no edit, as planned.

## Known Stubs

None. `ALREADY_RIGHT` is imported in main_window.py for 19-05 and not used yet (as the plan states).

## Threat Flags

None. Mitigations of the plan's register: T-19-13 (the seam returns `dialog.changed()`, True only for an Accepted question; the declined-generate test checks the settings bytes and the missing backup folder; the helper answers yes only for True, WRITE or Yes), T-19-14 (the outcome lines come from untouched code and the root and catalog-job tests keep asserting them), T-19-15 (parent from `_live_origin`, WR-01 except block unchanged, the deleted-origin and raising-dialog tests), T-19-16 (every fixture keeps the answer it had; the conftest guard fails a real exec).

## Next Phase Readiness

Ready for 19-05. The real `_exec_path_var_dialog` exec path (window-modal beside the User Guide) is exercised by no test yet; 19-05 adds that real-dialog check. The old `test_main_window_dialogs_are_window_modal_and_leave_the_guide_usable` "path question" case still uses `REAL_QUESTION` (the `_question` box, kept for the Pin confirm) and should move to the real dialog there. The CLAUDE.md paragraph about the path-variable question still describes it as a Yes / No question with No as the default; the doc plan should update it.

## Self-Check: PASSED

- Files exist: tests/path_var_seam.py (created, LF); kicad_lib_manager/main_window.py and the ten test files (modified, CRLF kept in main_window.py, test_main_window.py, _root, _import, _migration, _chooser and test_checkout_warning.py; LF kept in _project, _catalog_jobs, _addons and _catalog).
- Commits exist: d19d4f7, 77d16f0, a733a16, cd999c4 (ancestors of HEAD).
- Acceptance greps of the three tasks print their expected counts; the automated commands of all three tasks pass, including the quick run.
