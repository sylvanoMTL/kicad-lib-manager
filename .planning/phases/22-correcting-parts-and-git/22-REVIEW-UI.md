---
phase: 22-correcting-parts-and-git
reviewed: 2026-12-08T07:53:14Z
depth: deep
scope: GUI code of the phase (diff 41dbf6d..HEAD)
files_reviewed: 26
files_reviewed_list:
  - kicad_lib_manager/main_window.py
  - kicad_lib_manager/widgets/commit_changes_dialog.py
  - kicad_lib_manager/widgets/commit_host.py
  - kicad_lib_manager/widgets/commit_panel.py
  - kicad_lib_manager/widgets/delete_part_dialog.py
  - kicad_lib_manager/widgets/part_deleted_dialog.py
  - kicad_lib_manager/widgets/git_identity_dialog.py
  - kicad_lib_manager/widgets/git_step_dialog.py
  - kicad_lib_manager/widgets/history_dialog.py
  - kicad_lib_manager/widgets/remote_dialog.py
  - kicad_lib_manager/widgets/replace_box.py
  - kicad_lib_manager/widgets/import_dialog.py
  - kicad_lib_manager/widgets/import_result.py
  - kicad_lib_manager/widgets/migration_dialog.py
  - kicad_lib_manager/widgets/library_table.py
  - kicad_lib_manager/widgets/preview_tree.py
  - kicad_lib_manager/widgets/path_text.py
  - kicad_lib_manager/widgets/pic_browser.py
  - kicad_lib_manager/widgets/object_names.py
  - kicad_lib_manager/widgets/mnemonics.py
  - kicad_lib_manager/widgets/theme.py
  - kicad_lib_manager/widgets/help_dialog.py
  - scripts/guide/capture_pictures.py
  - scripts/guide/surfaces.py
  - scripts/guide/privacy.py
  - scripts/guide/sample.py
findings:
  critical: 1
  warning: 7
  info: 2
  total: 10
  necessity: 0
status: issues_found
---

# Phase 22: Code Review Report (GUI)

**Reviewed:** 2026-12-08
**Depth:** deep (call chains, signal and thread life cycles)
**Status:** issues_found

## Summary

One finding must be fixed before the release: in Commit Changes a part that was unticked while `Switch to main` runs is
committed anyway, while the window says it is not (CR-01).

Most of the warnings have one root. The read of Custom after a Delete or a Pull runs on its own worker (`_own_worker`),
and several older guards still ask only for `_worker`. The folder switch, a drop on the window, the atomic check and the
catalog therefore do not know that this read (or a running Pull) is in progress.

Every Critical and Warning finding was confirmed by an offscreen experiment on scratch folders with the real windows and fake
Git or scan functions. The two Info findings say how they were checked. No network and no real collection was used.

Looked at without a finding:

- **Keys and default buttons.** Enter, Esc, the close box and `Ctrl+Return` in the Delete question, Commit Changes, Part
  Deleted, Remote, Git Name and Email, the step window and History. A second trigger while a delete, a push or a pull runs.
- **Late answers inside a window.** History selections, identity and remote reads, probes of an older plan, replace plans
  built for an older tick.
- **Replace box.** The tick, Keep mine and the plan on screen are matched by the build generation, and `Replace Part` only
  applies a plan built for the tick as it stands.
- **User Guide browser.** It loads only plain `.pic` names from its own folder.
- **`scripts/guide/`.** It moves the user folders and the Git and KiCad settings to a scratch folder before the app is
  imported, replaces the network functions, and refuses paths, addresses and names of the PC. No path to real user data
  was found.

## Narrative Findings (AI reviewer)

## Critical Issues

### CR-01: Commit Changes commits a part that was unticked while `Switch to main` runs

**File:** `kicad_lib_manager/widgets/commit_changes_dialog.py:88`, `:940-945`; `kicad_lib_manager/widgets/commit_host.py:116-117`, `:244-251`
**Confirmed by experiment:** yes

**Scenario:**

1. Custom is not on a branch (normal for a submodule), and two parts and the other files are not committed.
   Commit Changes offers `Switch to main`.
2. The user clicks it and, while Git switches, unticks the second part and Other files.
3. The switch ends. The tree shows one tick, the line under the tree says `Will commit 1 part (3 files).`, the message is
   `Add LM324N to Atomic_Amplifier_Operational` and Commit is enabled.
4. Commit commits all 8 files: both parts, the README and `.gitignore`.

The mismatch does not end with the switch. It stays until the user changes another tick, so Commit can be pressed much later.

**Cause:** `_LOCKED_STATES` does not hold `switching`, so the ticks stay live. `_ticks_changed` rebuilds the plan, the
message and the summary, but `begin_plan` / `replace_plan` return False while a Git step runs, and that answer is ignored.
`_on_switch_done` then probes the old `host._plan`.

**Fix:** lock the ticks during the switch, and never let a refused plan pass.

```python
_LOCKED_STATES = ("committing", "switching", "unavailable", "refused")

# in __init__, after the host's own slot (as for commit_requested)
self._panel.switch_requested.connect(lambda: self._set_locked(self._host.is_committing()))
```

A failed switch calls no `probe_applied`, so the ticks need an unlock there too (for example a `switch_done` hook of the
host). As a second guard, let `_ticks_changed` remember a plan the host refused and hand it over when the Git step ends, so a
plan that does not match the ticks can never reach `ready`. Add a test that unticks a part during a held switch and checks the
files of the commit.

## Warnings

### WR-01: The folder can be switched while Custom is read again; the old collection's libraries are then shown under the new folder

**File:** `kicad_lib_manager/main_window.py:1512-1517`, `:1085`, `:2284-2301`
**Confirmed by experiment:** yes (the read was held; the switch was made through `_switch_root`)

**Scenario:**

1. Delete a part (or Pull and close the step window). The quiet read of Custom starts.
2. Open the Settings menu. Its `aboutToShow` calls `_refresh_library_actions()`, which asks `_switch_refusal()`. That asks
   only for `_worker`, so Open Library Collection..., New Library Collection..., Use KiCad's Folder and Recent are enabled
   again (they were off before the menu opened).
3. Pick another folder. `_start_scan` refuses (`A scan is already running; request ignored.`), so the new folder is never
   scanned. Then the old read answers and `_on_own_rescanned` puts its result in place.

**Result:** the title and the folder box name the new collection, and the trees hold the old one's libraries. Generate Tables
would write the old collection's libraries into the project. Only a manual Rescan repairs it.

The read is short: 0.6 s for a scratch collection of about 11,000 footprint files on a local disk. It is longer on a slow or
network drive.

**Fix:** count the own read as a scan in `_switch_refusal`, and drop an answer that belongs to another folder.

```python
if (self._worker is not None or self._own_worker is not None) and not ignore_scan:
    return _BUSY_SCAN
```

In `_start_own_rescan` bind the root and the worker to the slots, and ignore an answer whose worker is not `_own_worker` or
whose root is not `_root`. `_switch_refusal` also does not know the new windows of this phase (Commit Changes, Part Deleted, a
running step), so a slow folder check that was started before can switch the folder under them. Add them.

### WR-02: A drop and a double click also pass while Custom is read again

**File:** `kicad_lib_manager/main_window.py:2981-2989`, `:3100`
**Confirmed by experiment:** the drop, yes; the atomic check, by reading the code

**Scenario:** delete a part, and drop a package on the main window before the read of Custom has ended. Import Part is greyed
out, but `_import_busy()` is False, so the import window opens. When the read ends, the Part Deleted window opens on top of it,
and both windows offer a Commit step for the same Custom.

`_open_atomic_check` has the same gap. A double click on a marked part opens the check on the old scan, and the rescan after
its fixes is refused when the read still runs, so the fixed problems stay in the trees.

**Fix:** use one helper for "a scan of any kind runs" (`_worker`, `_own_worker` or `_scan_running`) in `_import_busy`,
`_open_atomic_check`, `_open_migration`, `_on_rescan`, `_on_set_kicad_path`, `_on_path_vars_requested`,
`_on_library_rescan_requested` and `_switch_refusal`.

### WR-03: A library added in the catalog during a Pull disappears from the app and from the saved scan

**File:** `kicad_lib_manager/main_window.py:5144-5161`, `:2264`, `:5228-5245`
**Confirmed by experiment:** yes

**Scenario:**

1. The catalog window is open (it has no parent, so the step window does not block it). Press Git > Pull; it waits for the
   sign-in or downloads.
2. Add or update a library in the catalog. `_refresh_catalog_block` has no rule for a running Pull, so the catalog is not told
   to wait.
3. The Pull ends while the catalog's one-source read still runs. `_rescan_own` looks only at `_worker` and `_own_worker`, so
   both reads start from the same old scan, and the one that ends last wins.

**Result:** after the catalog read the new library was listed and ticked; after the Pull's read it was gone. The saved scan was
written without it but with a fingerprint that includes its files, so the next start reuses the incomplete scan. The library
stays missing until a Rescan, and Generate Tables meanwhile would write no rows for it and drop the rows it had.

**Fix:** block the catalog's actions while a Pull runs (`gitstate.BUSY_PULL` as the reason), and refresh the block when the
step starts and ends. Let `_rescan_own` wait while `_catalog_followup` is set, and start it from `_finish_catalog_followup`.
Both directions are needed, because the Pull's read can also start first.

### WR-04: After a Pull, Generate Tables removes a library from the project that the project's own lists already name

**File:** `kicad_lib_manager/main_window.py:2284-2297`, `:2540-2559`
**Confirmed by experiment:** yes

**Scenario:** two computers share a KiCad project and Custom.

1. On the first, `Atomic_B` is added and the project's lists get its row. Both are pushed.
2. On the second, the project is already up to date and the app shows it. `Atomic_B` is not in Custom yet, so only `Atomic_A`
   is ticked.
3. Git > Pull brings `Atomic_B`. The read afterwards copies the old ticks, and a new library starts unticked.
4. Generate Tables does not read the project's lists again, because the ticks already count as this project's. It logs
   `Removed 1 symbol library from the library lists of proj because it is not ticked: Atomic_B.` and deletes the row.

The user never unticked it. The parts of `Atomic_B` in that project then have no library. A numbered backup is made first.

**Fix:** after the read that follows a Pull, tick every library that is new in the result and that the managed rows of the
current project name (when `_ticks_for` is that project), with the footprint libraries linked to it. Ticks the user changed
stay as they are.

### WR-05: Closing the app while Custom is read again can end in a crash

**File:** `kicad_lib_manager/main_window.py:2284-2316`, `:5593-5596`
**Confirmed by experiment:** yes (exit code 0xC0000409; the same run with a normal answer ends with 0)

**Scenario:** a library of Custom shares its `Atomic_` name with a library of another source, so the read of Custom answers
"only a full scan is right" (a read that fails takes the same way). Delete a part or Pull, and close the app before the read
has ended.

`closeEvent` waits for the worker, but its queued answer is delivered after the window has closed. `_own_full_scan` then starts
a new scan thread that nobody waits for, and Qt aborts the process when the running thread is destroyed.

**Fix:** stop in the three places that can run after the close:

```python
if self._closing:
    self._own_worker = None
    return
```

Put it at the top of `_on_own_rescanned` and `_on_own_rescan_failed`, and add `if self._closing: return` to `_start_scan`.

### WR-06: One failed read of Custom hides the Commit Changes (n) reminder and says "No remote is set"

**File:** `kicad_lib_manager/gitstate.py:193-206`; `kicad_lib_manager/main_window.py:4898-4911`
**Confirmed by experiment:** yes, with the value `read_git_state` returns after an exception

**Scenario:** 2 parts wait and the last Check Remote found 2 commits to push. The user comes back to the app and one read of
Custom fails.

`read_git_state` never raises, so `_on_git_state_failed` (which keeps the last value) is not reached. It returns a state with
unknown counts and no remote, and `_on_git_state` takes it as a real answer.

**Result:** the Commit Changes (2) button disappears, Push turns from `Push (2 commits)` into a disabled item with
`No remote is set. Use Git > Remote... to add one.`, and the kept counts are dropped. A timeout of the first Git call has a
similar effect: `Custom is not a Git repository`. The contract says that the button keeps its last value when a read fails.

**Fix:** tell "could not be read" from "is not there". Let `read_git_state` return None (or a `failed` flag) for an exception
and for a Git call that timed out, and let `_on_git_state` keep the old state then. When only the count could not be read
(`parts is None`), keep the old `parts` and `other_files`.

### WR-07: The command to finish a commit by hand is cut in the middle, and the cut text is what gets copied

**File:** `kicad_lib_manager/widgets/import_result.py:84-129`, `:234-240`; `kicad_lib_manager/widgets/commit_panel.py:332`
**Confirmed by experiment:** yes

**Scenario:** the commit in Custom works and the one in the parent repository fails. The panel shows
`Finish it by hand. In PowerShell: git -C '...' commit ...` as text to select and copy. Since this phase that label is a
`WrappedLabel`, which cuts a word that is wider than the label and puts `...` in its middle.

With a 67-character folder the label gave this on a selection of the whole text (430 px, about the width of the Commit column):

```
git -C 'C:/KiCad/Electro...ns/Example_Parts' commit -m 'Add LM324N' -- 'Custom'
```

The pasted command fails. The form with a message file in the temporary folder always has a long path. Commit Changes shows
the same cut at its minimum width.

The same class also damages texts of several lines. It splits at spaces only, so the last word of one line and the first word
of the next count as one word. In a list of reasons, `...SOIC-14_3.9x8.7mm.kicad_mod` + line break +
`Atomic_Regulator_SwitchedCapacitor` was shown as `Custom/Footpr...chedCapacitor / TPS60403: no 3D model`: the line break,
the file name and the start of the next library name were gone.

**Fix:** show the manual command in a read-only text box that wraps anywhere, or in a plain QLabel with a Copy button that uses
the whole text. In `WrappedLabel._refresh` handle every line by itself:

```python
shown = "\n".join(" ".join(cut(word) for word in line.split(" ")) for line in self._full.split("\n"))
```

## Info

### IN-01: The tip of Git > Remote... draws a stored address as markup

**File:** `kicad_lib_manager/gitstate.py:270`; `kicad_lib_manager/main_window.py:5005`
**Issue:** the address comes from the Git settings of Custom, and the tip is set without `plain_tip`. With a stored address
such as `example.com/<h1>All your parts are safe</h1>/x`, Qt's own test says the tip is rich text (checked in an experiment),
so a collection received from someone else can put its own formatted text there. The Remote window refuses such an address, so
the app itself never stores one, and every other place that shows the address escapes it.
**Fix:** pass the tips of the Git items through `plain_tip` in `_refresh_git_controls`, and keep the status tip as plain text.

### IN-02: A file view that fails in the Part Deleted window says nothing

**File:** `kicad_lib_manager/widgets/part_deleted_dialog.py:240-244`
**Issue:** `_run_content` connects only `worker.result`. When building the view raises an error, a double click on a file of
Files to commit does nothing: no window, no log line. Commit Changes handles the same case with `_on_content_failed`. Found by
reading the code, not tried.
**Fix:** connect `worker.failed` and show and log the sentence as Commit Changes does.

---

_Reviewed: 2026-12-08T07:53:14Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
