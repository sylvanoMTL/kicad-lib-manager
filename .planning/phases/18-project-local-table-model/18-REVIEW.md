---
phase: 18-project-local-table-model
reviewed: 2026-12-04T00:00:00Z
depth: standard
files_reviewed: 9
files_reviewed_list:
  - kicad_lib_manager/collection.py
  - kicad_lib_manager/kicad_process.py
  - kicad_lib_manager/kicad_project.py
  - kicad_lib_manager/main_window.py
  - kicad_lib_manager/widgets/catalog_dialog.py
  - kicad_lib_manager/widgets/help_dialog.py
  - kicad_lib_manager/widgets/library_table.py
  - kicad_lib_manager/widgets/notify.py
  - kicad_lib_manager/widgets/theme.py
findings:
  critical: 0
  warning: 1
  info: 4
  total: 5
  necessity: 1
status: issues_found
---

# Phase 18: Code Review Report (third review, gap rounds 2 and 3)

**Reviewed:** 2026-12-04
**Depth:** standard
**Files Reviewed:** 9
**Status:** issues_found

## Summary

Scope was the diff `0dbda8c..HEAD` of the nine files: the action bar and the green Import button, the locked ticks
(`set_ticks_locked`, `_LockedTickDelegate`, `_refresh_tick_lock`, `_project_box_reason`), the path-variable step
(`_sync_path_vars(origin, requested)`, `_question_parent`, `_end_path_var_step`), the drop deferral, the `show_outcome`
`deleteLater`, the catalog plan-time and discard-failure dialogs, the Toolhelp process snapshot with the tasklist retry,
the busy cursor, the `_log_root` / `_switch_root` resets and the `box_labels` trailing parts.

I read the full diff and the surrounding code, and checked these by experiment against the project's PySide6:
- removing `ItemIsUserCheckable` from locked rows does not change how a group's tristate propagates;
- the three-argument `QTimer.singleShot(0, self, callable)` fires;
- a `QMessageBox` created with a deleted parent raises `RuntimeError`.

The quick pytest run passes (6236 passed, 4 skipped).

Checked and found sound:
- The `_PROCESSENTRY32W` layout matches the Windows header. The invalid-handle comparison, the `CloseHandle` in `finally` and the retry rules match the docstring.
- `box_labels` picks the shortest tail that no namesake shares, and falls back to the whole folder.
- The lock refresh order is safe: `_refresh_generate_controls` is also called at the end of `_build_ui`, and `_refresh_tick_lock` guards the not-yet-built buttons and trees.
- The `_lock_row` tooltip save and restore round-trips, including an empty tooltip.
- `_end_path_var_step` is reached on every normal path.
- Every `check_write` call site in `main_window.py` is wrapped in the busy cursor, and the cursor is restored before any dialog opens.

One real defect was found (WR-01, a stale window handle that can wedge the path-variable step). The rest is minor.

## Warnings

### WR-01: A path-variable step keeps a window it started from that can be deleted before the step uses it, and the step then never ends

**File:** `kicad_lib_manager/main_window.py:3066-3072` (stored), `:2984-2992`, `:2966` and `:3035` (used as dialog parent), `:3114-3120` (used as dialog origin)
**Issue:** `_sync_path_vars(origin=...)` stores the originating window in `self._path_var_origin`. The step then runs asynchronously: a worker reads the process list, and the Yes/No question and the dialog open later, over that window. For Generate Tables pressed in the migration window (`_run_migration_generate` calls `_on_generate(origin=self._migration_dialog)`, which calls `_sync_path_vars(origin=origin)`), nothing stops the user closing the migration window while the check runs.

The migration dialog's `done()` and `closeEvent` only refuse while a migration run, a commit or one of its own workers is busy, and the path-variable worker is not one of those. `_on_migration_dialog_finished` then calls `dialog.deleteLater()`. When the worker answers, `_confirm_path_var_changes` does `self._question_parent = self._path_var_origin`, and `_question` or `_ask_kicad_open` runs `QMessageBox(..., self._question_parent or self)`. A deleted wrapper is still truthy, so the `or self` fallback does not apply. The constructor raises `RuntimeError: Internal C++ object (QDialog) already deleted` (reproduced with the project's PySide6).

The exception escapes from inside `sync_kicad_path_vars`, so `_on_path_var_check` stops before `_end_path_var_step()`. `_path_var_busy` then stays True for the rest of the session. `_switch_refusal` keeps returning `_BUSY_KICAD`, so every folder switch is refused, and every later `_sync_path_vars` returns at its first line. The same dead handle would also break `_notify_issues(..., origin=self._path_var_origin)` at `:3116`.

The window is small now that the Toolhelp snapshot is fast. It widens to several seconds when the snapshot fails and the tasklist fallback with its retry runs (two reads of 5 s each). The question only appears when a variable would actually change, which is the case the offer exists for.
**Fix:** Never hand a possibly deleted window to Qt, and make the step end regardless of what the question does.
```python
import shiboken6

def _live_origin(self):
    origin = self._path_var_origin
    return origin if origin is not None and shiboken6.isValid(origin) else None

# _confirm_path_var_changes
self._question_parent = self._live_origin()

# _on_path_var_check, notify call
origin=self._live_origin(),

# _on_path_var_check: make the cleanup unconditional
try:
    issues = sync_kicad_path_vars(...)
    ...
except Exception:
    self._end_path_var_step()
    raise
```
`_dialog_parent(None)` already falls back to the migration window, the import window or the main window, so passing `None` for a dead origin is correct.

## Info

### IN-01: Impossible-state guard on `plan.refusals` in `_notify_plan_refusals`

**File:** `kicad_lib_manager/widgets/catalog_dialog.py:2403`
**Category:** necessity
**Issue:** `refusals = tuple(getattr(plan, "refusals", ()))` guards against a plan with no `refusals` attribute. That state cannot occur. `_on_planned` receives an `ops.AddPlan`, which declares `refusals: tuple[Issue, ...] = ()` (`catalog/ops.py:127`). `_on_kicad_planned` receives a `pcm_ops.InstallPlan`, which declares `refusals` with no default (`catalog/pcm_ops.py:108`). Both callers already read plan attributes directly (`plan.reinstall`, `plan.acknowledged_on`, `plan.source`) before this call. The `getattr` default would also hide a future renamed field by silently showing no dialog.
**Fix:** `refusals = plan.refusals`.

### IN-02: `Source` enum values are now unused

**File:** `kicad_lib_manager/collection.py:95-103`
**Issue:** The commit changed the docstring to say the values are "internal names" and that the main window shows `_SOURCE_SENTENCES` instead. A search of the package and the tests finds no read of `Source.<X>.value` and no `Source(<value>)` construction, so the strings `"set by --library-root"` and so on are dead data that can drift from the real sentences.
**Fix:** Use `auto()` or short identifiers, or keep the strings and delete the sentence-like wording, so no one treats them as user text.

### IN-03: The module docstring of `kicad_process.py` says something `kicad_running()` does not do

**File:** `kicad_lib_manager/kicad_process.py:3-5`, `:134-140`
**Issue:** The new module docstring says "a failure to list processes ... never means 'KiCad closed'". That holds for `kicad_running_strict`. The non-strict `kicad_running` returns `strict(...) or []`, so an unreadable process list does mean "closed" there. It is by design for the D-15 warn-only paths (the path-variable step and the import hint), and `_on_path_var_check_failed` states it, but the module text now contradicts the behaviour a reader finds one screen down.
**Fix:** Word the module docstring as "`kicad_running_strict` never maps a failed listing to 'closed'; `kicad_running` does, for the warn-only callers".

### IN-04: A dead call and a stray action in the action bar

**File:** `kicad_lib_manager/main_window.py:1096`
**Issue:** `self._import_part_action.setIconText("Import Part...")` has no effect. The action is never added to a menu or toolbar, and the text it sets is the same as the constructor argument. `_import_part_action` exists only to hold the enabled state and tooltip that `_sync_import_bar_button` copies to the button, so it is a second `Import Part` action next to `_act_import`, and both must be kept in step in `_refresh_busy_controls` (`:1754` and `:1758-1759`).
**Fix:** Drop the `setIconText` line. Optionally make `_act_import` the single source and have `_sync_import_bar_button` read it, which removes the second action and its gating entries.

---

_Reviewed: 2026-12-04_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
