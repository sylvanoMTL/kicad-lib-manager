---
phase: 22-correcting-parts-and-git
reviewed: 2026-12-08T14:30:26Z
depth: deep
scope: GUI part of the fixes (diff a1b9b47..80ae0de, plans 22-27 to 22-29)
files_reviewed: 12
files_reviewed_list:
  - kicad_lib_manager/main_window.py
  - kicad_lib_manager/scan_cache.py
  - kicad_lib_manager/gitstate.py
  - kicad_lib_manager/widgets/commit_changes_dialog.py
  - kicad_lib_manager/widgets/commit_host.py
  - kicad_lib_manager/widgets/commit_panel.py
  - kicad_lib_manager/widgets/git_step_dialog.py
  - kicad_lib_manager/widgets/help_dialog.py
  - kicad_lib_manager/widgets/import_dialog.py
  - kicad_lib_manager/widgets/import_result.py
  - kicad_lib_manager/widgets/migration_dialog.py
  - kicad_lib_manager/widgets/part_deleted_dialog.py
findings:
  critical: 0
  warning: 2
  info: 1
  total: 3
  necessity: 0
status: issues_found
---

# Phase 22: Second Code Review Report (GUI fixes)

**Reviewed:** 2026-12-08
**Depth:** deep (signals, threads, window life cycles)
**Files Reviewed:** 12
**Status:** issues_found

## Summary

Nothing found here blocks the installer or the release. The ten findings of 22-REVIEW-UI.md are closed, and no regression
caused by the fixes was found. The two warnings are older than the fixes. One is a wait that never ends in the migration
window. The other is a Pull that sends the user to a window with nothing in it. Both need an unusual start.

### The findings of the first review

| Finding | Closed | How it was checked here |
|---|---|---|
| CR-01 | yes | Code read for every state of the panel; partial commits and a second commit in the same window, with real Git. The last look at the press was also tried with about 20,000 single characters in a part name: the message comparison gives no false alarm for a character a name can have |
| WR-01, WR-02, WR-03 | yes | Code read; random runs (below) |
| WR-04 | yes | Code read; the random runs compare the ticks before and after a last Rescan |
| WR-05 | yes | 30 runs in a process of their own, closed 0 to 400 ms after the start of: the first scan, a Rescan, the rescan of one library, the read of Custom, a read of Custom that fails, a delete. Every run ended with exit code 0; a close during a delete waited and then happened by itself |
| WR-06 | yes | One failed read right after the import window closed: the button, its number and the menu stayed right |
| WR-07 | yes | A parent commit that fails after Commit Changes committed everything: the sentence and the whole command stay on show on the `Nothing to commit` page |
| IN-01, IN-02 | yes | Code read and the new tests |

### What was run

All runs were offscreen on scratch folders, with no network.

- **The normal path**, with the real main window, real scans and real Git against a local bare repository: start, Commit
  Changes twice, Check Remote, Push, import without a commit, replace and commit, Generate Tables, Pull that combines both
  sides, delete the last part of a library, skip its commit, Commit Changes, Push, switch the folder, close. No dialog
  appeared, and the log, the counts and the enabled items were right at every step.
- **70 random runs** of 25 steps each with the real window and real scans on fake Git answers: Pull (good, halfway, refused,
  crashed), Rescan, rescan of one library, delete, ticks, project change, catalog jobs, folder switch and atomic fixes. About
  one read in seven failed on purpose, and one Git state read in five. At the end no read was waiting, no window was locked,
  every checked action was enabled and the last Rescan moved no tick. One run stopped in the test script itself, because it
  asked for the ticks after a failed first scan of a folder; that is not a fault of the app.
- The six test modules that cover these fixes: 339 passed (quick run).

## Narrative Findings (AI reviewer)

## Warnings

### WR-01: When the scan after a migration fails, the app waits for ever, and a later Rescan writes the library lists

**Classification:** WARNING
**Blocks the release:** no, it can wait. The scan must fail with an unexpected error, and only a collection with old library
names is migrated.
**File:** `kicad_lib_manager/main_window.py:2950-2973` (`_on_scan_error`), `:2680-2686`, `:2611-2615`, `:4590-4604`, `:1557`,
`:3595`, `:5402`
**Confirmed by experiment:** yes, with the real main window, a stand-in for the migration window and a scan that raises once
**Since when:** before the reviewed fixes. 22-29 closed the same wait for every other read, but not for the migration's own.

**Scenario:**

1. Run Migration ends well, and the quiet scan that follows fails. Only the log says so.
2. Press Generate Tables in the Result view. It says `Generate Tables runs when the rescan finishes`. No scan is running, so
   it never does, and a second press gives the same line.
3. Close the migration window. Commit Changes, Pull and Delete Part stay disabled with `Close the migration window first.`,
   and a folder switch is refused because `the migration window is open`. No such window is open. The catalog waits with its
   own migration sentence (read in the code, not tried).
4. Press Rescan, perhaps much later. It frees everything, but it also ticks all `Atomic_` libraries and runs the Generate
   Tables of step 2. In the experiment the Rescan rewrote the project's `sym-lib-table`, with a numbered backup. It would
   write into the project the box holds then.

**Cause:** `_on_scan_error` ends the wait of an import (`_finish_post_install(None)`) but not that of a migration:
`_pending_migration`, `_migration_scan_started` and `_generate_after_scan` stay set.

**Fix:** end the wait when the scan fails, and scan again at the next press, so Generate Tables never runs on the old scan.

```python
# _on_scan_error, beside the post-install step
if self._pending_migration and self._migration_scan_started:
    self._migration_scan_started = False
    self._migration_scan_failed = True       # cleared by _start_scan
    self._generate_after_scan = False        # a later Rescan must not write lists
    self._set_migration_status(line, Severity.ERROR)
```

`_start_waiting_read` must not start the scan again while `_migration_scan_failed` is set, or a scan that always fails would
repeat without end. `_on_migration_generate` starts the quiet scan itself when the flag is set and nothing is being read. The
three busy rules should count `_pending_migration` only while the flag is not set. Add a test that lets the scan after a
migration fail, presses Generate Tables, closes the window and presses Rescan.

### WR-02: Pull says "Commit them first" about files that Commit Changes does not show, and Push waits for the Pull

**Classification:** WARNING
**Blocks the release:** no, it can wait. It needs a second Git program that marked the files for a commit.
**File:** `kicad_lib_manager/gitsync.py:977-979`, `:1126-1129`; `kicad_lib_manager/importer/pending.py:153-161`
**Confirmed by experiment:** yes, through the real windows and real Git
**Since when:** the rule in Pull is older than the fixes. 22-REVIEW-2.md reports the same fault as its WR-02; this entry adds
what the user sees, so one fix closes both.

**Scenario:**

1. A part is imported and not committed. Another Git program, for example an editor, marks all files for a commit.
2. Delete that part in the app. The Part Deleted window correctly says `Nothing to commit`.
3. Commit the other parts with Commit Changes. The other computer has pushed a part meanwhile.
4. Press Pull: `Nothing was changed. These files are waiting for a commit ... Commit them first (Git > Commit Changes...),
   then pull.` It names the three deleted files.
5. Commit Changes is disabled: `Nothing to commit: every file in Custom is already committed.` Push is disabled too: `Pull
   first, then push.`

Nothing in the app leads out of this. The deleted files are still in Git's list (`AD`), although neither the last commit nor
the folder holds them.

**Fix:** leave entries that are in neither the last commit nor the folder out of the refusal, and make sure the combining step
does not carry them along. Or take them out of Git's list when the part is deleted or replaced.

## Info

### IN-01: After a Push or a Pull, Pull stays disabled with an old answer told as a fact

**Classification:** WARNING (Info tier: the behaviour is as 22-UI-SPEC.md specifies it)
**Blocks the release:** no, it can wait
**File:** `kicad_lib_manager/gitstate.py:380-381`, `:98`; `kicad_lib_manager/widgets/help_dialog.py:1463-1465`
**Confirmed by experiment:** yes, met on the normal path

**Issue:** push in the morning, leave the app open, and push a part from another computer at noon. Git > Pull is then disabled
with `Nothing to pull: Custom already has everything from {host}.`, which is no longer true. The way on is Check Remote, and
neither the tip nor that part of the User Guide names it. Before any answer Pull is enabled, so a restart helps too, which
makes the state look random.

**Fix:** let the tip say when it was true and what to do, for example `Nothing to pull at the last check. Press Check Remote to
ask {host} again.` Or keep Pull enabled: a press asks the remote anyway and answers `Nothing to pull` by itself.

---

_Reviewed: 2026-12-08T14:30:26Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
