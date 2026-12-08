---
phase: 22-correcting-parts-and-git
plan: 20
subsystem: ui
tags: [replace-part, import-window, replace-box, result-view, commit-step, pyside6, pytest]

requires:
  - phase: 22-09
    provides: importer/replace.py build_replace_plan, ReplaceInfo, ReplacePlan, InstallPlan.installed_symbols / replace_skip / sole_use, the Replace commit message
  - phase: 22-11
    provides: ReplaceInfo.differences / identical / details_only / mpn_differs, the keep input, the replace sentences, the Removed rows of the preview
  - phase: 22-19
    provides: WrappedLabel and the shared Result view (banner, Files lists, backup row, commit slot)
provides:
  - widgets/replace_box.py - ReplaceBox (show_installed, show_info, clear, forget_kept, is_replacing, is_active, kept_fields, set_keep, tick, heading_text; signals toggled and keep_changed)
  - the replace mode of the import window - one build worker path (build_answer / BuildAnswer), the tick, the strip, the button, the failure surface, the log lines
  - ImportResultView.show_result in replace mode - the Replaced banner, Files removed, the backup row always shown
  - MainWindow - _PostInstall.replaced, the Replaced status bar text, the Commit Changes count read again, no done-with-a-warning dialog for a replace, Replace Part as the title of a real problem of the table step
  - importer/form.py - noop_text(part, library) and replace_ready_text(counts); the old `Nothing to install` sentence exists nowhere
  - importer/replace.py - ReplaceInfo.settled, replaced_text, not_restored_text, failed_text(folder="")
  - tests/test_import_dialog_replace.py (18 quick tests and the slow acceptance run through the real windows)
affects: [22-21, replace-part, import-window, owner-hand-test]

actuals:
  tokens: 22700
  tasks: 2
  commits: 2
  # tokens: chars/4 over git diff 1382208..HEAD (code and tests; .planning excluded)

tech-stack:
  added: []
  patterns:
    - "The replace tick is part of what a build is matched to: _request_rebuild reads (tick, kept fields) with the options, a queued rebuild keeps its own pair, the worker builds a replace plan only for a ticked request and the result is accepted only for the newest generation, so an answer for an older tick state is dropped and Replace Part is off until the newest answer is there"
    - "The tick belongs to (library, vendor symbol): _sync_replace_target clears it (and the kept fields) in every snapshot and every state update when either changed, so a rebuild can never be asked with a tick that was given for another part"
    - "A press applies only the rendered plan and only when plan.is_replace equals the tick (T-22-48)"
    - "One failure surface for a replace: _report_replace_failure logs the sentence once and opens one Replace Part dialog; the install's failure banner is never shown in replace mode"

key-files:
  created:
    - kicad_lib_manager/widgets/replace_box.py
    - tests/test_import_dialog_replace.py
  modified:
    - kicad_lib_manager/widgets/import_dialog.py
    - kicad_lib_manager/widgets/import_result.py
    - kicad_lib_manager/importer/form.py
    - kicad_lib_manager/importer/replace.py
    - kicad_lib_manager/main_window.py
    - tests/test_import_dialog.py
    - tests/test_import_form.py
    - tests/test_main_window_import.py

key-decisions:
  - "The window decides nothing about a replace: it asks build_replace_plan (with build=core.build_plan, so the tests' fakes still apply) and shows the ReplaceInfo it gets; the box shows only for a part that plan.installed_symbols holds, and never reads the disk"
  - "ReplaceInfo.settled (new) lists the conflict keys the replace settled itself (this part's symbol, footprint and 3D model), so the window hides exactly those rows and another part's conflict stays an ordinary row; a choice the user made for a settled key is left out of the reasons"
  - "A replace into an installed part that is identical (or differs only in kept fields) is the plan's own no-op: the strip says `Nothing to replace: this package is identical to ...`, Replace Part is off, the box says `Nothing differs from the installed part.` when no row differs"
  - "Replace Part says the replace happened with the log lines of UI-SPEC section 10: `Replaced {part} in {library}`, `{n} files written, {k} removed. Backup: {folder}`, and `Removed unused files: ...` only when files were removed; the apply step's own `Installed ...` line is not logged for a replace"
  - "A rollback that could not put every file back is worded as such and never says `Nothing was changed`"

patterns-established:
  - "ReplaceBox is a view of ReplaceInfo: show_installed(part, library, uncommitted) for the heading, show_info(info) for the muted and amber lines, clear() untick-hide-forget without a signal, set_keep(key, ticked) for plan 22-21's tick boxes"

requirements-completed: []

coverage:
  - id: D1
    description: "The owner's case: a part imported wrong is imported again from a corrected package, the window shows the Already installed box (never ticked), the tick turns the button into Replace Part with the ready-to-replace strip, one press replaces the part, the Result view says Replaced with Files removed and the backup, the commit message starts with Replace {part} in {library}, and a field added by hand is still in the library"
    requirement: "PART-01"
    verification:
      - kind: integration
        ref: "tests/test_import_dialog_replace.py#test_replace_an_installed_part"
        status: pass
    human_judgment: false
  - id: D2
    description: "Through the real windows on a scratch collection with real git: wrong part imported and committed from the Result view, imported again, the replace offered, replaced, the Commit Changes count read again while the import window is open, committed as `Replace LM2904 in ...`, the commit holds the deleted and the added footprint"
    requirement: "PART-01"
    verification:
      - kind: integration
        ref: "tests/test_import_dialog_replace.py#test_acceptance_a_wrong_part_imported_again_is_replaced_and_committed (slow)"
        status: pass
    human_judgment: false
  - id: D3
    description: "Nothing is replaced without the tick and a press: the tick is never set by the app, cleared with the library, the symbol, the typed name and the package, an answer for an older tick state is dropped, Replace Part is off until the newest answer is there, and a replace plan is never applied with the tick off"
    requirement: "PART-01"
    verification:
      - kind: unit
        ref: "tests/test_import_dialog_replace.py (test_the_tick_is_never_set_by_the_app_and_unticked_nothing_changes, test_the_tick_and_the_kept_fields_are_cleared_when_the_library_changes, test_replace_part_is_off_until_the_newest_answer_is_there, test_a_press_with_the_tick_off_never_applies_a_replace_plan and three more)"
        status: pass
    human_judgment: false
  - id: D4
    description: "A failed replace is one Replace Part dialog with the sentence (reason and backup folder), the same sentence once in the log, no banner and the old part byte for byte; a crashed worker, a refusal at the last question and a rollback that could not restore everything have their own sentence; a plain install keeps its banner and its Install Part dialog"
    requirement: "PART-01"
    verification:
      - kind: unit
        ref: "tests/test_import_dialog_replace.py (test_a_failed_replace_is_one_dialog_one_log_line_and_the_old_part_is_still_there and four more)"
        status: pass
    human_judgment: false
  - id: D5
    description: "The import of a new part looks and works exactly as before (box hidden, Install Part, the ready line, the Installed banner and log line); every existing import test passes, with the three pins of the old no-op sentence moved to the new one"
    verification:
      - kind: unit
        ref: "tests/test_import_dialog_replace.py#test_a_new_part_is_imported_as_before and tests/test_import_dialog.py (the whole module)"
        status: pass
    human_judgment: false
  - id: D6
    description: "After a replace the main window says Replaced in the status bar, reads the Commit Changes count once more, runs the quiet rescan and opens no done-with-a-warning dialog; a real problem of the table step is titled Replace Part"
    requirement: "PART-01"
    verification:
      - kind: unit
        ref: "tests/test_main_window_import.py#test_a_replace_says_replaced_counts_custom_again_and_opens_no_warning_dialog, #test_a_replace_titles_the_dialog_of_a_real_problem_replace_part"
        status: pass
    human_judgment: false
  - id: D7
    description: "How the box, the ticked window, the identical case and the Result view read on screen (Segoe UI 9, made-up parts)"
    verification:
      - kind: manual_procedural
        ref: "shots22/replace.png in the session scratchpad (replace_1.png to replace_5.png), read with the Read tool"
        status: pass
    human_judgment: true
    rationale: "How the wording and the spacing read on the owner's screen is for the owner"

duration: about 90min (not timed)
completed: 2026-12-08
status: complete
commits: 2
plan_head_before: 1382208e282327de158baf63802c75191b3e4df4
plan_head_after: 3736398989bf8c09d161d2d98ca76efa0ccb7b2c
---

# Phase 22 Plan 20: Replace the Installed Part from the Import Window Summary

**Importing a part that is already installed now shows an Already installed box with an unticked `Replace the installed part`; the tick turns Install Part into Replace Part (built on the worker, matched to the newest answer, cleared with the part and the library), one press replaces the part and the Result view says Replaced, lists the removed files and the backup, and proposes `Replace {part} in {library}`; a failure is one Replace Part dialog and the plain import is untouched.**

## Performance

- **Duration:** about 90 min (not timed)
- **Completed:** 2026-12-08
- **Tasks:** 2 (tracer, one surface per failure)
- **Files modified:** 10 (2 created, 8 modified)

## Accomplishments

- **The box and the tick** (`widgets/replace_box.py`): a `SURFACE_HEADER` frame (object name `replaceBox`) at the top of the left column, above Items: the heading `{part} is already installed in {library}.` (a WrappedLabel, plain text, so `A&B` and `<` show as typed and a 150-character name is cut in the middle), the tick `Replace the installed part` (accessible name the same), the muted sentence of what Replace does, the amber not-committed line, and the muted or amber lines of the plan (`Nothing differs from the installed part.`, the details-only line, the MPN sentence). Never pre-ticked.
- **The replace mode, kept apart from the plain import.** The tick and the kept fields are read together with the options in `_request_rebuild` (a rebuild that waits keeps its own pair, `_queued_replace`). The worker function `build_answer` builds `core.build_replace_plan(..., build=core.build_plan, keep=...)` only for a ticked request; otherwise it builds the plain plan with `core.build_plan` exactly as before and only looks up the part's default name when the plan says the library holds one. The result is a `BuildAnswer(plan, part, info)`; `_on_build_result` accepts it only for the newest generation, then shows or hides the box (`_sync_replace_box`) and hides the conflict rows the replace settled (`_sync_conflicts(plan, settled)`). Every branch that is not replace mode keeps its code path; the 311 existing and new import dialog tests pass.
- **Button, progress and strip.** `Replace Part` (still `PRIMARY_BUTTON_QSS`, enabled by the same reasons), `Replacing...` while it runs, `✓ Ready to replace: {new} new, {modified} modified, {removed} removed, {unchanged} unchanged files`, `Nothing to replace: this package is identical to {part} in {library}.` for a replace with nothing to write, and `{part} is already installed in {library}. Tick Replace the installed part to replace it.` for an unticked no-op (the old `Nothing to install` text is gone from code, tests and docs).
- **Only the rendered plan, only with the tick.** The button is enabled only when the plan on screen is current and `plan.is_replace` equals the tick, and `_on_install_clicked` refuses once more when they differ.
- **The result.** The Result view's banner reads `✓ Replaced {part} in {library}`, `Files removed (n)` (Mono, Show rule, hidden when none) sits under Files written, the backup row is always shown (`Backup folder: not made` with Open folder off when no folder is known), and the commit step proposes the Replace message of plan 22-09. The log gets `Replaced ...`, `{n} files written, {k} removed. Backup: {folder}` and, only when files were removed, `Removed unused files: ...`.
- **One failure surface.** In replace mode `_on_install_done` and `_on_install_failed` send the failure to one dialog titled `Replace Part` and one log line with the same sentence; the banner is not shown. `failed_text` fills reason and backup folder; a refusal at the last question keeps its own sentence (warning level); a rollback that could not put every file back says so; a plain install keeps its banner and its `Install Part` dialog.
- **The main window.** `_PostInstall.replaced`, the status bar text `Replaced {part} in {library}`, `_refresh_git_state()` after the table step of a replace (also while the import window is open), the title `Replace Part` for a real problem of that step, and no done-with-a-warning dialog (the rows and the log carry the lines).

## Task Commits

1. **Task 1 (tracer): the box, the tick, Replace Part, the Result view, the main window** - `d1b54f0` (feat)
2. **Task 2: one surface per failure, the tick follows its part, the plain import as before** - `3736398` (test)

The tracer gate (interactive, `human_verify_mode` end-of-phase, automated-only verify) was re-run end to end before Task 2: `test_import_dialog_replace test_import_form test_main_window_import test_checkout_warning` (137 passed) and the `--full` run of `test_import_dialog test_commit_changes_git test_main_window_commit_button test_import_dialog_replace` (359 passed, the slow acceptance run included). Verified end to end, then Task 2.

## The signals and methods of ReplaceBox (for plan 22-21)

```python
class ReplaceBox(QFrame):                       # widgets/replace_box.py, object name "replaceBox"
    toggled = Signal(bool)                      # the user clicked the tick (clicked, so never from clear() or the window's own calls)
    keep_changed = Signal()                     # the user changed a Keep mine tick (the window connects it to _request_rebuild)
    show_installed(part, library, uncommitted=False)   # heading + amber line; shows the box; the tick keeps its state
    show_info(info: ReplaceInfo | None)         # replaces the muted/amber note lines; None = a plain import's plan
    clear()                                     # untick without a signal, forget kept fields, hide
    forget_kept()                               # unticking starts the rows from their defaults again
    is_replacing() / is_active()                # tick on and box on show / box on show
    kept_fields() -> dict[str, bool]            # only the ticks the user changed (the `keep` input of build_replace_plan)
    set_keep(key, ticked)                       # remember one tick and emit keep_changed
    tick() -> QCheckBox / heading_text() -> str
```

## Files Created/Modified

- `kicad_lib_manager/widgets/replace_box.py` (new) - the box
- `kicad_lib_manager/widgets/import_dialog.py` - `BuildAnswer`, `build_answer`, the replace state, the tick rules, the strip, the button, the failure surface, the log lines, the tab order
- `kicad_lib_manager/widgets/import_result.py` - the replace banner, `Files removed`, the always-shown backup row
- `kicad_lib_manager/importer/form.py` - `noop_text(part, library)`, `replace_ready_text`
- `kicad_lib_manager/importer/replace.py` - `ReplaceInfo.settled`, `replaced_text`, `not_restored_text`, `failed_text(folder="")`; `already_installed_text` removed (unused; the sentence is `form.noop_text`)
- `kicad_lib_manager/main_window.py` - `_PostInstall.replaced`, the status bar text, the table step's title and no warning dialog, the Commit Changes count
- `tests/test_import_dialog_replace.py` (new, 18 quick tests and 1 slow), `tests/test_import_form.py`, `tests/test_import_dialog.py`, `tests/test_main_window_import.py`

## Decisions Made

See key-decisions. Further points:

- **The not-committed amber line shows after the tick, not before.** It needs Git (`ReplaceInfo.uncommitted`), and looking at an installed part must not start Git processes; the box therefore shows the line from the first replace plan on. UI-SPEC section 7 reads as if it were there from the start.
- **The KiCad-open line of the box is not built here** (it is plan 22-21's, with the table and the file lists); the Result view's own KiCad notice after the install is unchanged.
- **Picture:** `shots22/replace.png` (and `replace_1.png` to `replace_5.png`) in the session scratchpad: 1 the corrected package with nothing ticked, 2 ticked (Replace Part, the ready strip, the Removed row), 3 an identical package ticked, 4 the Result view after Replace Part, 5 the box with 150-character names, `&` and `<`. Read with the Read tool; made-up parts, never committed.

## Deviations from Plan

### Plan-versus-code notes (behaviour as planned)

1. **`importer/replace.py` is touched** (it is not in the plan's file list): `ReplaceInfo.settled` (the window cannot tell which conflicts the replace settled without it), `replaced_text`, `not_restored_text`, `failed_text(folder="")` (a failure before any backup has no folder to name), and `already_installed_text` removed (nothing used it; the plan puts the sentence in `form.noop_text`). The 97 replace tests pass unchanged.
2. **The tick clears with the symbol, the typed library and the package through one rule** (`_sync_replace_target`, key = library text and vendor symbol), not through one handler per control; the tick also clears while the library name is typed, before the quiet period ends.
3. **The Task 2 code was written with Task 1.** The failure routing, the tick rules and the log lines share hunks of `import_dialog.py` with the tracer; the Task 2 commit carries the tests that pin them (and the extra tests that came out of writing them), as in plan 22-11.
4. **The worker-crash sentence says `Nothing was changed`** as the plan asks ("a worker that crashes does the same"), but a crash outside the transaction cannot be proven to have left no file behind; it has no backup folder sentence. A rollback that is known to have failed uses `not_restored_text` instead.
5. **`plan.is_replace` is read with `getattr`** in the main window and the Result view: the window tests use stand-in plans (`types.SimpleNamespace`) that have no such attribute.
6. **The noop strip falls back to `plan.symbol_name`** when the build said no part is installed: `test_noop_strip` builds a no-op plan for a part the library does not hold; a real no-op always has its part in `installed_symbols`.
7. **Pinned tests changed by the plan:** `tests/test_import_form.py` (`noop_text`), `tests/test_import_dialog.py` (two pins of the old no-op sentence; the first now also asserts the box is offered and not ticked).
8. **New files are LF** (the plan says CRLF for `replace_box.py`; the execution rules say new files are LF). **Two CRLF edits went through short byte-preserving scripts** instead of the Edit tool (three string replacements in `import_dialog.py`, one inserted block in `tests/test_main_window_import.py`); every other CRLF edit used the Edit tool, and the line-ending counts (`\r\n` equals `\n`) were checked after each.
9. **The slow acceptance run lives in `tests/test_import_dialog_replace.py`** with its own `real_window` fixture (the plan names that file for "the whole replace path"); it needs `real_git_state`, so it is marked slow.

### Auto-fixed Issues

None needed fixing beyond the notes above.

**Total deviations:** 0 auto-fixed, 9 notes. **Impact:** none on the safety behaviour; the notes are additive.

## Issues Encountered

None. The quick gate was green on the first run after the last change.

## Known Stubs

None.

## Threat Flags

None. No network endpoint, auth path or schema; the window writes only through `apply_plan`. T-22-48 (a replace of a part the user did not mean) is mitigated and tested: the tick is never set by the app, a click is the only way it is set, it is cleared when the part, the library or the package changes, an answer for an older tick state is dropped and only the rendered plan of the current inputs can be applied. T-22-50 (a replaced version that cannot be found again) is mitigated: the backup row is always shown, the not-committed line shows from the first replace plan on, and the commit step proposes the Replace message (tested on real git).

## What plan 22-21 still has to add before the feature is complete and safe to use

- **The table of what differs and Keep mine** inside the box: build it from `ReplaceInfo.differences` and call `ReplaceBox.set_keep(key, ticked)` from its tick boxes; the window already rebuilds on `keep_changed` and passes `kept_fields()` as `keep` (only for a ticked request); `Difference.kept` is what the tick shows. Until then a replace keeps only what `build_replace_plan` keeps by default (a field only the installed part has stays, every other field takes the package's value) and the user cannot choose per field.
- **The lists `Files that will be removed (n)` and `Files kept for other parts (n)`** (`ReplaceInfo.removed`, `ReplaceInfo.kept` with `KeptFile.users/new_name/unread`), so the user sees what goes and what stays before pressing Replace Part. Today the removed files are visible only as `Removed` rows in the preview tree and in the strip's count.
- **The KiCad-open line of the box** (the window's check runs only after an install today: `_start_kicad_check`).
- **The reasons.** The plan's ERROR issues of a refused replace are `replace.mpn` and `replace.base` (not `install.replace_*`); `form.blocking_reasons` shows them today as `Error: {text}` with target `plan`. 22-21 turns them into the contract's reason texts with the target `replace` (the tick is already registered in `_reason_targets["replace"]`).
- **The box's `base_of` sentence** (the strip carries it today through the plan's issue) and the preview tree's amber `Removed` tone check.
- **The guide and CLAUDE.md** (`Replacing a part that is already installed`, the replace half of `Correcting a part`, a Replace bullet), `tests/test_plain_language.py` SCANNED gaining `widgets/replace_box.py`, the long-text geometry backstop for the box in the real dialog (the standalone box with 150-character names, `&` and `<` was checked in the picture), and the `requirements mark-complete` for PART-01.

## Next Phase Readiness

- The window works end to end: a corrected package of an installed part is replaced on one press, committed with its message, and a failure is one dialog. 22-21 adds the choice per field and the file lists.
- Quick gate: 8329 passed, 4 skipped (three symlink-privilege skips, one real-KiCad-config skip; budget 10), 134.6 s. Slow modules with `--full` (`test_import_dialog test_commit_changes_git test_main_window_commit_button test_import_dialog_replace test_replace_git test_main_window_delete test_main_window_import`): 480 passed.
- Pre-publish scan of the files of each commit: clean.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-08*

## Self-Check: PASSED

- Created files exist: `kicad_lib_manager/widgets/replace_box.py`, `tests/test_import_dialog_replace.py`.
- Commits `d1b54f0` and `3736398` are on `main` and ancestors of HEAD; `git rev-list --count 1382208..HEAD` was 2 before this summary.
- Acceptance: `grep -c "Nothing to install" kicad_lib_manager/importer/form.py` prints 0; `grep -c "build_replace_plan" kicad_lib_manager/widgets/import_dialog.py` prints 3; `grep -c "class ReplaceBox" kicad_lib_manager/widgets/replace_box.py` prints 1; `grep -c '"Replace Part"' kicad_lib_manager/widgets/import_dialog.py` prints 2; the automated commands of both tasks pass.
