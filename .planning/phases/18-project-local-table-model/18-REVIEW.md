---
phase: 18-project-local-table-model
reviewed: 2026-12-02T00:00:00Z
depth: standard
files_reviewed: 9
files_reviewed_list:
  - kicad_lib_manager/kicad_project.py
  - kicad_lib_manager/library_scanner.py
  - kicad_lib_manager/main_window.py
  - kicad_lib_manager/table_generator.py
  - kicad_lib_manager/widgets/backup_dialog.py
  - kicad_lib_manager/widgets/help_dialog.py
  - kicad_lib_manager/widgets/migration_dialog.py
  - kicad_lib_manager/widgets/project_picker.py
  - tests/conftest.py
findings:
  critical: 1
  warning: 4
  info: 5
  total: 10
  necessity: 2
status: issues_found
---

# Phase 18: Code Review Report

**Reviewed:** 2026-12-02
**Depth:** standard
**Files Reviewed:** 9
**Status:** issues_found

## Summary

Reviewed the changes since `1fafbe4` in the nine listed files, plus the callers and callees they touch (`kicad_files`, `kicad_process`, `widgets/background.py`, `_merge_table`, `_add_entry`). `necessity-review.md` was not read for this review, so the two necessity findings (WR-03, IN-02) rest on grep evidence from the repo alone; WR-03 is provable, IN-02 is judgement.

The core of the phase is sound:
- `kicad_project.check_write` runs the guards in the documented order.
- The global-folder test uses `kicad_common.json` plus `os.path.samefile` over every version folder, and it is scratch-aware and `KICAD_CONFIG_HOME`-aware.
- Lock judgement reads at most 4 KiB. It never follows a non-regular entry, reads the process list only when a lock exists (or the folder cannot be listed), and never writes a lock.
- Project resolution runs off the GUI thread, and the `_project_seq` guard plus `BackgroundTask.cancel` make the newest answer win.
- Managed-row removal keeps non-managed rows byte for byte, and the backup comes before the write.
- The shadow check reads every version folder and never writes.
- The tick read-back only reads.

I checked the lock cases by running `kicad_project.judge_lock` on a scratch folder: no lock, a lock of another user, a lock of this user with and without KiCad running, an unreadable process list, a garbage lock, a lock that is a folder, a BOM, and a JSON list. All gave the documented answers.

The one blocker is in how the ticks and the written project can drift apart (CR-01): the write target is resolved fresh at Generate, but the ticks are only re-read when a confirm event fires. A second, narrower case of the same drift is WR-01. `_prune_dest_items` is confirmed production-dead (WR-03).

Already known and not re-reported: the duplicate "Existing ... found" lines, Generate staying enabled for an unusable folder, and the layout of line A.

## Critical Issues

### CR-01: A typed or pasted project is written with the previous project's ticks (Ctrl+G does not confirm the box)

**File:** `kicad_lib_manager/main_window.py:3049-3113` (with `1508-1522`, `2105-2119`, `3187-3190`)
**Issue:** The ticks follow the project only through `_on_dest_changed`, which is wired to `editingFinished` and `textActivated`. `_on_generate` does not use it. It resolves the box text fresh with `check_write(self._dest_text(), ...)` and writes into that project. `QLineEdit.editingFinished` fires on Return or focus loss, and Ctrl+G is a window shortcut that leaves the focus in the line edit. The documented ways to pick a project include pasting its folder or the path of its `.kicad_pro` into the box. So the sequence "paste project B's folder, press Ctrl+G" never reads B's ticks:
- `_dest_text()` returns the typed text, `check_write` resolves it to project B, and `write_project_tables` writes the ticks of the previously read project A into B's lists.
- Every managed row of B that A did not have ticked is removed. The log names them and a numbered backup exists, but the write is against D-07 ("ticks are read back from the picked project").
- `_remember_project` then marks B as the current project, and the next confirm of B does not re-read (`_ticks_for` is set only for the project written, so B now looks consistent).

The Generate button has the same window while the background resolve of B is still pending (focus loss starts it, the click can arrive first on a slow folder). I confirmed this by reading the signal wiring and the code path. I did not run the GUI.

**Fix:** Before the write, make sure the ticks belong to the project about to be written. Do this only when the ticks came from a *different* project (not when `_ticks_for` is `None`, so manual ticks after a failed startup scan stay valid):
```python
project = check.state
key = os.path.normcase(str(project.file))
if self._ticks_for is not None and key != self._ticks_for:
    self._read_ticks_for(project)          # or _apply_project_ticks + _populate_tree
    return self._generate_stop(Issue(
        Severity.WARNING, "generate.ticks_changed",
        f"The ticks were read from the library lists of {project.name}. Check them, then press Generate Tables again.",
    ))
```
The simpler alternative is to call `_resolve_project()` / `_keep_typed_destination()` from `_on_generate` and refuse while `self._project_check is not None`.

## Warnings

### WR-01: `_ticks_pending` is never consumed after a per-library rescan or a failed scan

**File:** `kicad_lib_manager/main_window.py:2105-2119`, `1797-1808`, `1896`, `2121`
**Issue:** `_read_ticks_for` sets `_ticks_pending = True` whenever `self._worker is not None`. `_worker` is also the `LibraryRescanWorker` of the right-click "Rescan this library" (line 1788) and the scan whose end is `_on_scan_error`. Only `_on_scan_finished` (line 1896) consumes the flag. Picking project B while a per-library rescan runs therefore leaves the trees on project A's ticks with B in the box, and nothing re-reads them. A later Generate then has the CR-01 effect. A later full Rescan (`startup` false, flag still true, project a project) replaces whatever the user ticked meanwhile with B's ticks. That contradicts "Rescan keeps the ticks you set". The flag is also never cleared when the box moves to a non-project, so it can fire at a much later, unrelated Rescan.
**Fix:** Consume the flag in `_finish_scan`, which every worker ends in, after `self._worker = None`:
```python
if self._ticks_pending and self._scan_result is not None and self._project.kind == kicad_project.PROJECT:
    self._ticks_pending = False
    self._apply_project_ticks(self._scan_result, self._project)
    self._populate_tree(self._scan_result)
```
Also clear `_ticks_pending` in `_on_project_resolved` / `_on_project_failed` when the state is not a project.

### WR-02: The off-thread project check is undone by synchronous disk access in the same handlers

**File:** `kicad_lib_manager/main_window.py:3171-3190`, `1597-1613`, `1333-1338`, `1308-1331`
**Issue:** `_resolve_project` was built so that "a folder on a dead network drive never freezes the window". `_on_dest_changed` and `_use_destination` call `_log_existing_tables(self._dest_path())` first, on the GUI thread. That does `dest.is_dir()`, `path.exists()` and a parse of both lists, so a dead UNC project blocks for tens of seconds before the background check even starts. This is the same call that produces the already-known duplicate log lines, but the freeze is a separate consequence. `_use_destination` additionally calls `kicad_project.resolve` synchronously, and `_remember_project` -> `_set_dest_items` -> `remembered_projects` resolves up to 10 recent entries (`is_file`, `scandir`, `samefile`) synchronously after every Browse pick, Generate and Install Part. The old switch path avoided exactly this with `check_exists=False` plus a worker.
**Fix:** Move the "Existing ... found" logging into `_on_project_resolved` (after the background answer, for a project state only). That also removes the double log of the known issue (a). Resolve the Browse pick through `_resolve_project` instead of calling `resolve` synchronously. Resolve the recent list from a worker, or keep the old `check_exists=False` shortcut and prune afterwards.

### WR-03: `_prune_dest_items`, `_on_dest_existence` and `_dest_check` are dead in production (necessity)

**File:** `kicad_lib_manager/main_window.py:1451-1506`, `568-569`, `3812-3813`
**Category:** necessity
**Issue:** The only production caller of `_prune_dest_items` was the `follow` branch of the library-folder switch, which this phase removed (D-06). `grep` finds `_prune_dest_items` called only from `tests/test_main_window_project.py:736`, and `_on_dest_existence` only from that method and two tests. The `_dest_check` attribute, its cancel in `closeEvent` and the comment "the existence check of the Destination entries after a switch (WR-08)" describe a flow that cannot occur. `remembered_projects` already drops gone entries synchronously every time the box is filled, so the code is not a defence for anything that can still happen. The tests keep it alive and give false confidence about the box.
**Fix:** Delete `_prune_dest_items`, `_on_dest_existence`, the `_dest_check` attribute and its cancel, and rewrite the three tests to drive `_set_dest_items`. If asynchronous pruning of a project deleted while the app runs is wanted, call `_prune_dest_items` from WR-02's fix instead of leaving it unreferenced.

### WR-04: Install Part refuses the Library tables row (and hides the Generate hint) for installs that need no list write

**File:** `kicad_lib_manager/main_window.py:2184-2193`
**Issue:** `check_write` now runs before the branch on `pending.new_library`, for every install. For an install into an existing library nothing is written unless a stale row needs repointing. With no project picked, or the project open in KiCad (the normal state while someone designs and imports parts), the row now shows the refusal, the log gets an amber line, and the function returns before the `import.not_in_tables` / `generate_hint` branch. The user loses the "press Generate Tables to add it" hint exactly when it matters, and sees "Close this project in KiCad first" for a write that was never going to happen. CLAUDE.md describes the refusal for a table write that is attempted. For an existing library the old code refused only for a blank box.
**Fix:** For `not pending.new_library`, run `add_project_entries(..., add_missing=False)` only after the cheap checks, or run `check_write` lazily when `add_project_entries` reports a `table.entry_updated` candidate. At minimum, keep the Generate hint when the refusal is `generate.project_open*`.

## Info

### IN-01: `_remember_project` runs after a failed Generate

**File:** `kicad_lib_manager/main_window.py:3113`
**Issue:** CLAUDE.md says "a successful Generate ... put the project first". `_remember_project(project)` runs unconditionally, also when `written.failed` (nothing written, backup failed), and after `_sync_path_vars()` may have shown a modal question.
**Fix:** Call it only when `not written.failed`, before `_sync_path_vars()`.

### IN-02: `write_tables` and `add_library_entries` have no production caller

**File:** `kicad_lib_manager/table_generator.py:531-536`, `663-672`
**Category:** necessity
**Issue:** Both are now thin wrappers over `write_project_tables` / `add_project_entries`. `grep` finds no caller in `kicad_lib_manager/` (the importer only mentions `write_tables` in a docstring), only in tests and a comment. `write_tables` also passes `name=dest_folder.name`, a meaning that no real caller would want. They keep the old API alive for tests only.
**Fix:** Point the tests at `write_project_tables` / `add_project_entries` and delete the wrappers, or mark them as test helpers.

### IN-03: Non-project paths are saved into the 10-slot recent history

**File:** `kicad_lib_manager/main_window.py:3171-3185` (`_use_destination`, else branch)
**Issue:** A Browse pick that resolves to anything but a project (a `.kicad_pro` inside KiCad's global folder, a vanished file, a missing folder) is passed to `add_dest_to_history`. `remembered_projects` then hides it, but it takes one of the 10 stored slots and pushes a real project out. Old folder entries from earlier versions occupy slots the same way, so "up to 10 recent projects" holds only after they age out.
**Fix:** Do not store a non-project in the else branch (show it as typed text only). Optionally rewrite the stored history once at start to the remembered projects.

### IN-04: The pin action only checks that the box is non-blank

**File:** `kicad_lib_manager/main_window.py:2915-2920`
**Issue:** `_on_setup_chooser` guards on `self._dest_path() is None`. That is true for any absolute text, so a typed folder that is no project, a missing folder or KiCad's global folder is accepted, and the Atomic_ names are read from lists in it. CLAUDE.md says the names come from "the project picked in the KiCad project box".
**Fix:** Use `kicad_project.check_write(..., ticked=True)`-style resolution (or `self._project.kind == PROJECT`) and log the matching refusal otherwise.

### IN-05: A typed `.kicad_pro` that does not exist silently resolves to another project

**File:** `kicad_lib_manager/kicad_project.py:154-174`
**Issue:** For text ending in `.kicad_pro` that is not a file, `resolve` falls back to the parent folder and returns the single project found there. Typing `...\old.kicad_pro` (deleted) in a folder holding `new.kicad_pro` shows and writes `new`. The user gets no hint that the typed file was not used. With several projects it reports `several`, which is also not the real cause.
**Fix:** When the typed path names a `.kicad_pro` file that does not exist, return `ProjectState(MISSING, folder=path)` (text: "This project file does not exist").

---

_Reviewed: 2026-12-02_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
