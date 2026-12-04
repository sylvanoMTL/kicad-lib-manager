---
phase: 19-menu-regroup
reviewed: 2026-12-04T00:00:00Z
depth: standard
files_reviewed: 8
files_reviewed_list:
  - kicad_lib_manager/catalog/names.py
  - kicad_lib_manager/collection.py
  - kicad_lib_manager/kicad_setup.py
  - kicad_lib_manager/library_scanner.py
  - kicad_lib_manager/main_window.py
  - kicad_lib_manager/widgets/help_dialog.py
  - kicad_lib_manager/widgets/path_vars_dialog.py
  - scripts/catalog/wurth_to_catalog.py
findings:
  critical: 0
  warning: 6
  info: 4
  total: 10
  necessity: 0
status: issues_found
---

# Phase 19: Code Review Report

**Reviewed:** 2026-12-04
**Depth:** standard
**Files Reviewed:** 8
**Status:** issues_found

## Summary

Reviewed the diff `99b3aeb..HEAD` of the eight files, with the code the changed hunks call (`fsutil.read_source`, `kicad_project.resolve`, `catalog.manifest.path_vars`, the test seam in `tests/path_var_seam.py` and the conftest guard).

What holds up: the menu regroup itself (every action is created once and added to one menu; mnemonics are unique inside each menu; the `Select All` / `Deselect All` buttons and menu items are set from one list in `_refresh_tick_lock`); `notify.show_outcome(` still has exactly one caller in `main_window.py` (line 3597); the Pin tick's Qt auto-toggle is undone correctly in `_on_pin_item` (Qt flips the check state before `triggered`, the handler sets it back and the step's end shows the real state); `_exec_path_var_dialog` is the one seam, and the conftest guard `_no_real_path_vars_dialog` makes a real `exec` fail a test; the dialog parent is always checked with `_live_origin()` before use; `names.path_var_owners` agrees with `manifest.path_vars` (same id order, same winner for a shared variable). No stale `File >` paths remain in the package, README or scripts for moved items. Both orchestrator notes are confirmed (WR-01 and WR-02 below). No critical issues. The real defects are one crash on hand-edited settings, a GUI-thread disk read on every Settings menu open, a busy-state leak in the Pin/Unpin step, a stale status-bar message, a wrong Unpin log sentence and the two doc/code disagreements.

## Warnings

### WR-01: User Guide says "git worktree" where the log / dialog line says "second working copy of the library" (orchestrator note 1, confirmed)

**File:** `kicad_lib_manager/widgets/help_dialog.py:196-197` and `:203` (also `:429`, `:468`); `kicad_lib_manager/kicad_setup.py:379`
**Issue:** This phase rewrote the path-variable refusal in `library_scanner.py:140-146` into plain words ("This library folder (...) is a second working copy of the library, so the path variables were not changed. Open the main copy of the library instead (Settings > Library Folder > Open Library Collection...)"). The new User Guide paragraphs (lines 196-197 and 203, which say the dialog "says why ... with the same sentence as the log line") still call the same condition "a git worktree", so the guide promises a sentence the user will not see and uses a term the app's plain-language rule forbids. The Pin / Unpin refusal for the same condition (`_chooser_refusal`, `kicad_setup.py:379`: "the library folder ... is a git worktree") was not changed either, so one condition now has two wordings in two refusal dialogs, and Unpin (new in this phase) reuses the old one.
**Fix:** Use one phrase everywhere a user reads it. In `help_dialog.py` write "or the library folder is a second working copy of the library" at 196-197, 203, 429 and 468. In `kicad_setup.py:379` change to `f"{refusal_text}: the library folder {repo_str} is a second working copy of the library. Open the main copy of the library instead (Settings > Library Folder > Open Library Collection...)."` and keep the code `chooser.worktree_refused`. CLAUDE.md (developer-facing) may keep "git worktree".

### WR-02: CLAUDE.md says Ctrl+Return answers Keep Current Variables; the dialog does nothing on Ctrl+Return (orchestrator note 2, confirmed)

**File:** `CLAUDE.md:57` (GUI Behavior, Library folder bullet, "Open Library Collection..." paragraph); `kicad_lib_manager/widgets/path_vars_dialog.py:5-6`; test `tests/test_path_vars_dialog.py:55-80`
**Issue:** CLAUDE.md states "Esc, the close box, Enter and Ctrl+Return all answer it". The code and its test say otherwise: `QDialog.keyPressEvent` only handles Enter/Return with no modifier, so Ctrl+Return is ignored and the dialog stays open and unanswered (`assert dialog.isVisible()  # Ctrl+Return does nothing`). UI-SPEC.md:328 also says "never triggered by Enter, Ctrl+Return or Space" for Change Variables, which is true, but it does not say Ctrl+Return answers Keep. The module docstring (`path_vars_dialog.py:5-6`) says "Enter, Esc, Ctrl+Return and the close box all answer No", which is also wrong for Ctrl+Return. The behaviour is safe (nothing is written); the documents are wrong. CLAUDE.md is the GUI contract, so a later change could "fix" the code to match it.
**Fix:** Edit CLAUDE.md:57 to "Esc, the close box and Enter all answer it (Ctrl+Return does nothing), so nothing is written without a click on **Change Variables**" and the docstring to "Enter, Esc and the close box answer No; Ctrl+Return does nothing".

### WR-03: The Pin tick reads the project folder on the GUI thread every time the Settings menu opens

**File:** `kicad_lib_manager/main_window.py:3388-3403` (`_pins_all_atomic`, `_refresh_pin_tick`), connected at `:291`
**Issue:** `settings_menu.aboutToShow` now calls `_refresh_pin_tick`, which runs `kicad_project.resolve(self._dest_text(), ...)` (`is_file` / `is_dir`, `kicad_common.json` probe, `samefile` per KiCad version folder, `scandir`), then `atomic_libraries_pinned` (`kicad_common.json` plus both library tables). The rest of this app deliberately keeps these probes off the GUI thread because a project on a disconnected drive or an unreachable share blocks the window (`_start_project_check` at `:1641-1662` runs the same `resolve` in `run_in_background`; `tests/hungcheckchild.py` and the `closeEvent` comment "A check still blocked on a dead drive is abandoned on its daemon thread" exist for this). Opening a menu is not an action the user started: with a dead-drive project in the box, opening Settings (the way to reach Open Library Collection... and escape the situation) freezes the window. Orchestrator context: UI-SPEC Amendment 2 says "never by a background thread"; that rule is the cause, and it conflicts with the dead-drive rule the app already follows. The press-time resolve in `_start_pin_step` (`:3426`) is user-initiated and pre-existing; the menu-open one is new.
**Fix:** Do not call `resolve` on menu open. Use the state the off-thread check already holds (`self._project`, `self._project_text`, set in `_on_project_resolved`) for the project part, and read only the two small settings files for the pinned part (still on the GUI thread, local files). In `_on_pin_item` keep the fresh `resolve` (a user press). Sketch:
```python
def _pins_all_atomic(self, *, fresh: bool = False) -> bool:
    state = (kicad_project.resolve(self._dest_text(), self._global_folders())
             if fresh else self._project)
    if state is None or state.kind != kicad_project.PROJECT:
        return False
    return atomic_libraries_pinned(state.folder)
```
and call `_pins_all_atomic(fresh=True)` only from `_on_pin_item`.

### WR-04: `_on_chooser_check` has no failure guard, so an exception leaves `_chooser_busy` set for the session

**File:** `kicad_lib_manager/main_window.py:3455-3486`
**Issue:** `_chooser_busy` is set at `:3436` and cleared only on the two normal exits (`:3457`, `:3484`). Everything between runs unguarded: `sync_kicad_chooser` (it calls `common_path.read_bytes()` and the backup / write helpers, which can raise `OSError` outside the `Issue` wrappers), `_log_issues`, the question dialog and `_notify_issues`. If any of them raises, the slot dies with `_chooser_busy` still True, and `_switch_refusal` then returns `_BUSY_KICAD` for the rest of the session: every folder switch is refused, the KiCad Path Variables... item stays greyed out and every later press of the Pin item returns silently (`_start_pin_step:3422`). The path-variable step got exactly this hardening (`_on_path_var_check` `except BaseException` block, "WR-01"); the Pin / Unpin step, which this phase extended with the unpin branch and the tick refresh, did not. Because the Pin item is now a toggle reached by a shortcut and a menu tick, the step runs more often.
**Fix:** Wrap the body so the busy flag always ends, except on the Retry path:
```python
def _on_chooser_check(self, names):
    if self._close_after_chooser:
        self._chooser_busy = False
        return
    retry = False
    try:
        ...  # the existing body; set retry = True before the early return of the Retry branch
    finally:
        if not retry:
            self._chooser_busy = False
            self._refresh_library_actions()
            self._refresh_pin_tick()
```

### WR-05: A Retry or a refusal prints "Try Pin Atomic Libraries in KiCad again" for an Unpin

**File:** `kicad_lib_manager/kicad_setup.py:671-675`
**Issue:** `chooser.keeps_changing` is the one sentence of the shared loop that was not moved into `_StepWords`: it ends `Try {PIN_ACTION_TEXT} again.` even when `unpin=True`. After an Unpin the log line and the `Unpin Atomic Libraries in KiCad` error dialog tell the user to run Pin, which is the opposite action. The same step moved every other Pin-only sentence (`running`, `ok_text`, `declined_text`, the not-found texts) into `_StepWords` for this reason.
**Fix:** Add a `retry_hint` field to `_StepWords` (`_PIN_WORDS`: `PIN_ACTION_TEXT`; `_UNPIN_WORDS`: `"Unpin Atomic Libraries in KiCad"`) and use `f"... Try {words.retry_hint} again."`.

### WR-06: The Now column crashes the dialog on a non-text value and shows an empty value as blank instead of `not set`

**File:** `kicad_lib_manager/widgets/path_vars_dialog.py:293` (`_cell(now)`, `:298-303`); the rows come from `kicad_lib_manager/library_scanner.py:_plan_changes` (`:225-235`) and `path_var_rows` (`:344-356`)
**Issue:** `_read_config` checks only that `environment.vars` is a dict; the values are passed through unchanged as the "Now" value. `_plan_changes` treats any value different from the wanted text as a change. The dialog then builds `QTableWidgetItem(now)` and `item.setToolTip(now)`. Verified with the real class: `PathVarsDialog([("KICAD_LIB_GITHUB", 5, "C:/x")], ...)` and the same with `True` or `["a"]` raise `TypeError` in `setToolTip` / `__init__`. A hand-edited or damaged `kicad_common.json` (trust boundary: a file another program also writes) therefore breaks the whole question: the exception leaves `_confirm_path_var_changes`, is re-raised by the `except BaseException` block of `_on_path_var_check` after the step is ended, and the user sees no dialog and no log line. The old text formatter (`old if old else '(not set)'`) tolerated every value. Also an empty-string value (`"KICAD_LIB_GITHUB": ""`) now shows an empty cell, where the old text and the UI contract ("an unset variable reads `not set`") show `not set`.
**Fix:** Normalise in `_build_table` (or in `path_var_rows` / the step), for example:
```python
shown = now if isinstance(now, str) and now.strip() else None
table.setItem(row, 1, self._cell(shown) if shown is not None else self._unset_cell())
```
A non-text value is then shown as `not set` (it would be overwritten anyway); add a test with `5` and `""`.

## Info

### IN-01: The status bar gives a timed message back for good

**File:** `kicad_lib_manager/main_window.py:3243-3246` and `:3264-3269`
**Issue:** `_start_path_var_check` remembers `statusBar().currentMessage()` and `_on_path_var_check` restores it with `showMessage(text)` (no timeout). Many messages shown before an offer are timed (`:2936` `Installed X into Y`, 5000 ms, followed by the table step and so by this check; `:998`, `:1303`, `:1349` for refusals). Restoring one without its timeout makes a stale "Installed X into Y" stay in the status bar until something else replaces it. The check also runs, and shows `Checking whether KiCad is open...`, for the offers that come by themselves (Generate Tables, Install Part, a switch, a catalog job); CLAUDE.md only describes the line for Settings > KiCad Path Variables....
**Fix:** Do not restore a message that was timed: remember it only if the status bar showed it for an untimed reason, or restore with the remaining time, or simply `clearMessage()` and let the status tip system refill. Show the line only for `requested=True` steps if the contract is meant to be on-demand only.

### IN-02: The Pin item's tip does not say that a click on the ticked item unpins

**File:** `kicad_lib_manager/main_window.py:862-874`
**Issue:** The text and tooltip stay `Pin Atomic Libraries in KiCad...` / "Pin the Atomic_ libraries at the top ..." in both states. When the item is ticked, the click removes the pins, and nothing on the item says so (the tick is the only cue). `Ctrl+Shift+K` is now a toggle too: a second press of a habitual shortcut opens the Unpin question. It is confirmed by a Yes/No question defaulting to No, so no data loss, but the state-dependent action is only discoverable in the User Guide.
**Fix:** In `_refresh_pin_tick` (and the end of the step) set the tip by state: ticked -> "Every Atomic_ library is pinned. Click to unpin them (your own pins and the columns stay)"; not ticked -> the current pin tip.

### IN-03: With every pin set but the columns missing, no menu route sets the columns any more

**File:** `kicad_lib_manager/kicad_setup.py:155-177` (`atomic_libraries_pinned`); `kicad_lib_manager/main_window.py:3405-3414` (`_on_pin_item`)
**Issue:** Pin also writes the `MPN` / `Manufacturer` columns in `eeschema.json`. The tick and the Pin-or-Unpin decision look only at the pinned lists, so when all `Atomic_` libraries are pinned (for example after KiCad reset `eeschema.json`, or the pins were set by hand) the item shows a tick and a click or `Ctrl+Shift+K` unpins instead of completing the columns; only the migration Result view's Pin button (`_on_setup_chooser`, pin only) still can. This is what UI-SPEC Amendment 2 / D-12 literally asks for, so it is a consequence of the spec rather than a coding slip; noting it because the user-visible result is a Pin that cannot be repeated from the menu.
**Fix:** Either accept and document it in the User Guide Pin section, or make the tick require the columns too (`atomic_libraries_pinned` reading `eeschema.json` `lib_tree.columns` through `plan_columns`), so a missing column shows no tick and a click pins.

### IN-04: Unpin is refused by gates that protect Pin writes, with advice that does not fit Unpin

**File:** `kicad_lib_manager/kicad_setup.py:371-390` (`_chooser_refusal`) and `:305-314` (`wrong_checkout_refusal`)
**Issue:** The wrong-checkout and worktree refusals exist so Pin does not pin libraries KiCad cannot find in the folder it reads (D-26). Unpin writes nothing about the library folder, yet it is refused by the same gates, and the wrong-checkout sentence still advises "press Generate Tables to point KiCad at this folder", which has nothing to do with unpinning. The doc says "the same checks" on purpose (D-12), so this is a judgement call; it also does not match the tick, which ignores the gates and so shows ticked in a state where the click is refused.
**Fix:** Either skip `_chooser_refusal` when `unpin` (the pins to remove are KiCad's own settings, not the folder's) or give Unpin its own short refusal without the Generate Tables advice.

---

## Dispositions (code fixer, 2026-12-04)

- WR-01 to WR-06, IN-01: fixed (one commit each, `fix(19): <id> ...`).
- IN-04: partly fixed. Unpin keeps the Pin gates (UI-SPEC Amendment 2); its wrong-checkout refusal no longer advises Generate Tables, and its worktree refusal uses the plain words.
- IN-02: accepted, owner-approved spec (the item's tooltip stays as it is).
- IN-03: accepted, owner-approved spec (the tick follows the pins only).

---

_Also noted, not counted (style): `kicad_setup.py:564` and `:654` read `read =_read_config(` and `fresh_changes =_plan_chooser_changes(` (missing space after `=`); `_confirm_chooser_changes` (`main_window.py:3360-3386`) and the two `sync_kicad_chooser` calls in `_on_chooser_check` (`:3461-3473`) repeat whole branches that differ only by a verb and `unpin=True`; passing `unpin=unpin` once would remove the duplication._

_Reviewed: 2026-12-04_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
