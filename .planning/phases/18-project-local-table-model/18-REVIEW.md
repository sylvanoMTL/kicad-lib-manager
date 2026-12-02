---
phase: 18-project-local-table-model
reviewed: 2026-12-02T00:00:00Z
depth: standard
files_reviewed: 10
files_reviewed_list:
  - kicad_lib_manager/importer/applier.py
  - kicad_lib_manager/kicad_project.py
  - kicad_lib_manager/main_window.py
  - kicad_lib_manager/table_generator.py
  - kicad_lib_manager/widgets/catalog_dialog.py
  - kicad_lib_manager/widgets/help_dialog.py
  - kicad_lib_manager/widgets/import_dialog.py
  - kicad_lib_manager/widgets/library_table.py
  - kicad_lib_manager/widgets/migration_dialog.py
  - kicad_lib_manager/widgets/notify.py
findings:
  critical: 0
  warning: 4
  info: 4
  total: 8
  necessity: 0
status: issues_found
---

# Phase 18: Code Review Report (re-review after gap-closure plans 18-09 to 18-19)

**Reviewed:** 2026-12-02
**Depth:** standard
**Files Reviewed:** 10
**Status:** issues_found

## Summary

I read `git diff 82952e5..HEAD` for the ten files and the whole function around each change. I also read the current `_on_generate`, `_install_tables`, the project-resolve chain (`_resolve_project`, `_on_project_resolved`, `_adopt_project_item`, `_remember_project`, `_on_project_list_checked`, `_refresh_generate_controls`), the scan finish and error paths, `_notify_failure` and every caller in the catalog window, and the `table_generator` dry-run path. I checked the result against the 18-UI-SPEC amendment A1 to A6 and the CLAUDE.md "Dialogs" and "Project library lists" bullets. I parsed the three biggest files with `ast` (no syntax errors). I did not run the GUI or the test suite.

The necessity rubric (`necessity-review.md`) was read. I found no necessity finding: nothing that runs guards against a state that cannot occur.

**All ten earlier findings are fixed.** Evidence per finding:

| Earlier finding | State | Where it is fixed |
|---|---|---|
| CR-01 typed project written with another project's ticks | Fixed | `_on_generate` (main_window.py:3279-3287) reads the ticks of the box's project first when `_ticks_for` differs, writes nothing, logs and shows `TICKS_CHANGED_TEXT` (the A6 copy). Generate is also disabled while the box is being checked (`_refresh_generate_controls`). |
| WR-01 `_ticks_pending` never consumed | Fixed | `_finish_scan` (1930-1937) consumes it for every worker ending, and `_resolve_project`, `_on_project_failed` and `_on_project_resolved` clear it when the box holds no project. |
| WR-02 synchronous disk access in the box handlers | Fixed for the handlers | `_log_existing_tables` is gone; `_use_destination` resolves off-thread (`_resolve_project(remember=True)`); `_remember_project` uses `project_from_file` and checks the list in `_check_project_list` on a worker. The remaining synchronous reads are presses by the user (`check_write` in Generate, `resolve` in `_on_setup_chooser` and in the existing-library branch of `_install_tables`) and the construction fill. |
| WR-03 dead `_prune_dest_items`, `_on_dest_existence`, `_dest_check` | Fixed | Removed; `grep` finds no reference in `kicad_lib_manager/`, `scripts/` or the root script. |
| WR-04 Install Part refused for installs that write nothing | Fixed | `_install_tables` runs a dry run (`add_project_entries(..., dry_run=True)`) and calls `check_write` only when a row would be added or repointed. The Generate hint survives a refusal-free install. `_add_entry` returns before the template write, the backup and the file write in dry-run mode. |
| IN-01 `_remember_project` after a failed Generate | Fixed | `if not written.failed:` (3329). |
| IN-02 `write_tables` and `add_library_entries` wrappers | Fixed | Both removed; no caller left. |
| IN-03 non-projects saved into the 10-slot history | Fixed | `_use_destination` stores only the answer of a project (`remember`). |
| IN-04 pin action checks only a non-blank box | Fixed | `_on_setup_chooser` resolves the box at the press and passes `state.folder` on as `_chooser_folder`. |
| IN-05 typed `.kicad_pro` that does not exist | Fixed | `resolve` returns `MISSING` with `file` set, `check_write` gives `generate.project_file_missing`, `state_line` and `state_note` give `MISSING_FILE_TEXT` (the A6 copy). |

The dialog routing (A4) is consistent in the places I traced: one `show_outcome` call per action run for Generate, Install Part's table step, the pin step, the scan the user started, the folder switch, the drop, the busy refusals, and each catalog failure branch (I looked for a branch that shows two boxes and found none). Background paths (`_on_view_failed`, `_on_net_failed`, `_on_index_failed`, `_on_check_failed`, the add-on folder read, the update checks) stay log-only. The items the owner listed as known are not repeated.

The four warnings are contract gaps and one blocking-call hazard. There is no incorrect-write or data-loss defect in what changed.

## Warnings

### WR-01: A message box shown from inside `dropEvent` holds the drag source (Explorer) until it is closed

**File:** `kicad_lib_manager/main_window.py:2505-2530`
**Issue:** `dropEvent` calls `_drop_ignored`, which calls `_notify`, which calls `notify.show_outcome`, which ends in `box.exec()` (notify.py:627). The nested event loop therefore runs while the drop is still being handled, and `event.ignore()` is only reached after the box is closed. On Windows the drop target runs inside the OLE drag-and-drop call of the source: Explorer is blocked until the user presses OK, and the dragged item is still shown as being dragged. The previous code only logged, so this is new with the A4 change. It is reachable with the plain case "drop a `.txt` file on the window".
**Fix:** Decide the drop first, then show the box on the next loop turn:
```python
def _drop_ignored(self, text: str):
    self._log.log(text, "warning")
    QTimer.singleShot(0, lambda: self._notify(_IMPORT_TITLE, [text], "warning"))
```
(`event.ignore()` then runs before the box opens.) Any test that reads the `dialogs` recorder right after `dropEvent` must process events once.

### WR-02: Path-variable dialogs started from the catalog window open over the main window, not over the catalog window

**File:** `kicad_lib_manager/main_window.py:3452` (with `2968-2974`, `3012`, `3905-3919`)
**Issue:** A4 says the dialog is "window-modal to the window the action started from" and names the catalog window explicitly. `_on_generate` got an `origin` (3452 passes the catalog for Generate Tables), but the path-variable step did not. `dialog.path_vars_requested.connect(lambda _id: self._sync_path_vars())` (the catalog's **Set Path Variables...** button) and `_offer_catalog_path_vars` (the offer after an Add or Reinstall) both reach `_on_path_var_check`, which calls `_notify_issues(...)` with no `origin`; `_dialog_parent()` then returns the main window. The box opens over the wrong window, and because the catalog window is a parentless sibling, it is not blocked by it. The `Change KiCad path variables?` question (`_question`) has always used the main window and has the same gap, but the new dialog is the one that A4 covers.
**Fix:** Carry the origin through the step, the same way Generate does:
```python
def _sync_path_vars(self, origin=None):
    if self._path_var_busy:
        return
    self._path_var_origin = origin
    ...
# in _on_path_var_check:
self._notify_issues(_PATH_VARS_TITLE, issues, ("config.kicad_running",),
                    ("config.retry", "config.declined"), origin=self._path_var_origin)
# connections:
dialog.path_vars_requested.connect(lambda _id: self._sync_path_vars(origin=self._catalog))
# _offer_catalog_path_vars: self._sync_path_vars(origin=self._catalog)
```
Clear `_path_var_origin` when the step ends.

### WR-03: A second "KiCad Path Variables" box opens after every Generate Tables and new-library Install Part on a machine where the step cannot run

**File:** `kicad_lib_manager/main_window.py:3012`, `3350`, `2305-2307`
**Issue:** `_sync_path_vars()` runs unconditionally after every Generate and after every Install Part that wrote a row. `sync_kicad_path_vars` returns a WARNING without doing anything when KiCad's settings folder is not found (`config.dir_not_found`, library_scanner.py:316-321), when `kicad_common.json` is missing (`config.not_found`, 327-332) or when the library folder is a git worktree (`config.worktree_refused`, 141-148). `_notify_issues` treats any WARNING or ERROR that is not the user's own answer as a dialog, and only `config.kicad_running` counts as "done with a warning". So on a machine without KiCad settings (CI, a rehearsal with `--scratch-root` and an empty `kicad/`, a worktree checkout), every Generate shows its own box and then a second box `KiCad Path Variables` with the same sentence, every time. That breaks "one dialog per action run" in practice and trains the user to dismiss boxes. The step is an offer, not something the user asked for, when it follows Generate or Install.
**Fix:** When the step runs as the follow-up of Generate or Install (not from the catalog button and not from a switch offer), show a dialog only for ERROR, or add the three "could not run" codes to the done codes so the `SHOW_DONE_WARNING_DIALOGS` switch can turn them off, or append their sentence to the Generate / Install dialog instead of opening a second one:
```python
_PATH_VARS_DONE = ("config.kicad_running", "config.dir_not_found", "config.not_found", "config.worktree_refused")
self._notify_issues(_PATH_VARS_TITLE, issues, _PATH_VARS_DONE, ("config.retry", "config.declined"), origin=...)
```

### WR-04: A failed "Discard Download" or "Keep Current Version" is logged as an error with no dialog

**File:** `kicad_lib_manager/widgets/catalog_dialog.py:2779-2790` (also `3011-3016`)
**Issue:** Every other failed catalog job now goes through `_notify_failure`. `_on_discarded` and `_on_update_discarded` log `LOG_DISCARD_FAILED` at `error` level when the download copy cannot be deleted (a file held by an antivirus scan or Explorer, for instance), then call `_leave_pages` and drop the flow. The action was started by the user (Discard Download, Keep Current Version, or the Back to List of a waiting download), the log line is an error, and A4 lists "every refusal or failure of an action the user started". `_notify_failure` needs `self._flow`, so the call has to come before `_leave_pages`. The consequence is real: the user closes the page believing the copy is gone and it stays in `ThirdParty/.staging/` (or KiCad's add-on staging folder) until the next start.
**Fix:**
```python
if isinstance(issue, Issue):
    text = LOG_DISCARD_FAILED.format(name=name, text=issue.text)
    self.log_line.emit(text, "error")
    self._notify_failure(self._failure_kind(), text, Severity.ERROR)
```
(in `_on_discarded` and `_on_update_discarded`, before `_leave_pages`). Leave `_release_download` (2793-2810) alone: it runs from `closeEvent` and from a folder switch and `_notify_failure` would be wrong there.

## Info

### IN-01: Missing space in the User Guide sentence about refused switches

**File:** `kicad_lib_manager/widgets/help_dialog.py:160-161`
**Issue:** The two string literals join as `...while a scan runs,while the import window or the migration window is open...` (the trailing space of the first literal was dropped when "with a message box," was added).
**Fix:** `"... the status bar, while a scan runs, "`.

### IN-02: `_ticks_for` is not reset when the library folder changes

**File:** `kicad_lib_manager/main_window.py:1233-1265` (`_switch_root`), `2154`, `2211`
**Issue:** `_switch_root` empties the trees and sets `_scan_result = None`, so every tick is gone, but it leaves `_ticks_for` at the project the ticks last came from. `_read_ticks_for` and the Generate guard (3281) both treat `_ticks_for == project` as "the ticks belong to this project". If the box holds no project when the new folder's start scan ends (the user cleared it), and the user then picks the same project as before the switch, the read is skipped and the trees stay empty; Generate then refuses with "No libraries selected", or the user ticks by hand and writes. A rare path, but the flag is wrong from the moment of the switch.
**Fix:** In `_switch_root`, next to `self._scan_result = None`: `self._ticks_for = None` (and `self._ticks_pending = False`).

### IN-03: Two projects of one name can still read the same in the box

**File:** `kicad_lib_manager/kicad_project.py:123-142`
**Issue:** `box_labels` adds `(parent folder name)` when two items share a name, and the docstring says "so two projects of one name stay apart". When the parent folders also share a name (`C:\work\proj\board.kicad_pro` and `D:\old\proj\board.kicad_pro`), both read `board (proj)`. The tooltip and the item data still tell them apart, but the visible text does not, and A1 says "never show the folder twice" while promising distinct items.
**Fix:** When a bracketed label is still not unique, use the whole parent folder for the labels that collide (the drive-root branch already does it).

### IN-04: Each outcome dialog stays behind as a hidden child of its parent window

**File:** `kicad_lib_manager/widgets/notify.py:619-627`
**Issue:** `QMessageBox(parent)` is never deleted. After `exec()` the box is hidden but still a child of the main window (or the import, migration or catalog window), so every box a long session shows is kept until that window is destroyed.
**Fix:** `box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)` before `exec()`, or `box.deleteLater()` after it.

---

_Reviewed: 2026-12-02_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
