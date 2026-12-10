# Deferred items found while drawing the User Guide pictures (plan 22-24)

Found in the real windows while they were drawn; none was caused by the picture work, so none was fixed there.
All four are fixed in plan 22-25.

## Deferred Items

- **Commit Changes at its minimum width hides the part names.** The Library column is fixed at 200 px and the Status column
  at 120 px, the Part column stretches, and the left panel may be as narrow as 380 px (`_LEFT_MINIMUM`): at the window's
  minimum size (760 px) the Part column is about 55 px wide and shows a tick box and no name. At the opening size (900 px) it
  is fine. The pictures use an 840 px window. A fix would give the Part column a minimum width (or raise `_LEFT_MINIMUM`).
  status: resolved
  **Fixed in 22-25:** the Part column keeps 190 px (`_PART_MINIMUM`), the Library column gives way first (down to 56 px, elided
  in the middle, the whole name as tooltip) and the right pane opens at its minimum (`_SPLIT_SIZES` 560 / 340), so the
  opening size keeps its 200 px Library column.
- **The Part Deleted window lists the library file twice when the last part of a library is deleted** (`Custom/Symbols/...:
  Deleted NE555P` and `Custom/Symbols/...: Deleted`). Both lines are true, but a reader sees the same file twice.
  status: resolved
  **Fixed in 22-25:** `ImportResultView._deleted_rows` lists one row per file path; the log and the commit message are unchanged.
- **The first-run window has a tall empty band under its heading** (about 60 px) before the grey sentence; the layout
  gives the heading row the height of the sentence.
  status: resolved
  **Fixed in 22-25:** heading and sentence take their own height, and a stretch below the choices keeps the spare height.
- **The app's own Git processes read the machine's system-wide Git settings** (`gitops._env` strips every `GIT_*` variable,
  `GIT_CONFIG_NOSYSTEM` and `GIT_CONFIG_SYSTEM` included), for example `core.autocrlf=true` of Git for Windows. Only the
  account's settings (the home folder) can be moved away from a run, which the pictures do. It is why the sample files of
  the pictures are written with Windows line ends: with LF files `cat-file --filters` gave the other line ends and the part
  looked "not committed yet".
  status: resolved
  **Fixed in 22-25 where it did harm:** the false "not committed yet" is gone (`gitops.committed_forms` compares with the
  CRLF form Git checks out and the LF form it stores). Reading the system-wide settings is unchanged and now harmless for
  the comparison; plan 22-26 may write the sample files of the pictures with LF.

## Found in plan 22-27 (not fixed there)

- **A model that comes back with another letter case keeps Git's old spelling.** `LM324N.step` is committed, deleted, and an
  import brings `LM324N.STEP`: the commit now works and records the new content under `LM324N.step` (the review's fix). A fresh
  clone then has `LM324N.step` while the footprint names `LM324N.STEP`. Windows and KiCad on Windows do not care; the atomic
  check compares names exactly, so it would report the model as missing in the clone. A fix would record the rename itself.
  status: open
- **A file saved by another program while a failed delete or install is being undone is overwritten by the undo.** The window
  is the time of the write itself plus about one second of retries for a locked file. It is the pattern of 22-REVIEW CR-01,
  in `importer/applier._rollback`; the original is in the backup folder, the save made in that second is not.
  status: resolved
  **Fixed in 22-28:** `fsutil.put_back` is the one rule of every undo (import, replace, delete, migration, atomic fixes): a file
  goes back only while it holds exactly what the app wrote, or is missing; the writes and deletes themselves look at the
  file again after each wait for a program that holds it.
- **Only Custom is asked who uses a file.** A part of another hand-made folder of the collection (not `Custom`, `ThirdParty` or
  `WurthElektronik`) that links `Atomic_Footprints:...` is not seen by Delete Part and Replace Part.
  status: open

## Found in plan 22-28 (not fixed there)

- **The undo of Pin Atomic Libraries in KiCad writes KiCad's settings file back without a look at it.**
  `kicad_setup._restore_common` puts `kicad_common.json` back when the second file cannot be written. KiCad is asked to be closed
  before the step, the window is the time of one file write, and a backup is made first. It could use `fsutil.put_back`.
  status: open
- **The library lists are replaced after one read.** `table_generator` writes `sym-lib-table` and `fp-lib-table` from what it read a
  moment before, and waits up to one second for a list that is held, without reading it again. A project open in KiCad is
  refused before, and a numbered backup is made first. `fsutil.atomic_write_text(guard=...)` would close it.
  status: open

## Found in plan 22-29 (not fixed there)

- **A row that comes into the project's lists after the ticks were read is still removed by Generate Tables** when its library was
  already in the collection and is not ticked (the project was updated by another Git program while the app was open). The log names
  it (`... because it is not ticked: ...`) and a numbered backup is made. Three tests pin this on purpose or by their set-up
  (`test_rescan_keeps_selection_by_rel_path_and_ignores_tables`, `test_generate_names_removed_libraries`,
  `test_generate_log_order`), so it needs a decision: ask again, or tick such rows as after a Pull.
  status: open
- **Most jobs of the migration window say nothing when they crash.** Its check, its inventory, the plan, the draft and the run connect
  only `result` of their worker, not `failed`; an unexpected exception leaves the window as it is (a run keeps it busy). The two file
  views say it since 22-29.
  status: open

## Found in the first hand test (2026-12-08)

- **Undo This Commit works on whole files (22-31).** A part deleted from a library that later commits changed again cannot be brought
  back alone; those commits are undone first, or the part is imported again. Bringing back one part of a library would need a
  part-by-part version of the undo.
  status: open
- **The app keeps no log file.** The log is on the screen only, so after a hand test nothing can be looked up but Git's own record.
  status: open
- **Test builds of one version look the same.** The first hand test was made with the superseded installer: same file name, same version
  in About.
  status: open

## Found in plan 22-31

- **After a Pull that was ended in the middle of one file, Pull can stay stuck where `core.autocrlf` is true** (the default of Git for
  Windows) and the file had Unix line ends, as the app writes its libraries. Played once with a throwaway test: the next Pull puts the
  file back with Windows line ends, Git takes the other length for a change, and every later Pull names the file as not committed
  (`These files have changes that are not committed ...`). No content is lost. It needs a process ended within the fraction of a second
  in which Git replaces that file. The undo of a commit has the cure: `pullfiles.UpdateFiles.sizes_from_the_list()` before the files go
  back; `gitsync._take_over` (before `put_back(only=arrived.redo)`) and `pullfiles.cut_off_pull` need the same call and a test.
  status: resolved
  **Fixed in:** the follow-up of 22-31 (22-31-SUMMARY.md, Follow-up)
- **The migration still refuses to start for files that hold nothing to commit** (only other line ends, or only an entry of Git's
  list). Its precheck reads `gitops.status_entries`, while Commit Changes and Pull leave such files out
  (`gitops.without_empty_entries`), so it asks for a commit that cannot be made. Seen in the code, not played; it matters only for a
  collection that still has old-style libraries.
  status: resolved
  **Fixed in:** 22-32

## Found in the third review (22-REVIEW-3), not fixed in plan 22-32

- **IN-01: an undo can bring back a link to a 3D model that is gone**, and only the result says so (the part no longer passes the atomic rule); the question gives no hint.
  status: open
- **IN-04: an undo (and a Pull) is not recorded in the parent repository**, and the app offers no step for it until the next commit.
  status: open

## Found in plan 22-32

- **Custom on no branch while its main is behind the remote's main** (a second computer after `git submodule update`): the app still
  refuses to switch, because main would go back to older files (D-15 of Phase 6). Its sentence sent the user to Pull, which needs a
  branch; it names a Git tool outside the app now. A way inside the app would move main forward and switch in one step.
  status: open
- **After Switch to main in the Commit Changes window the trees show the old commit's parts** until a Rescan, when main is ahead of it.
  Read in the code; the import window's Commit step has the same.
  status: open

## Found in the UI review (22-UI-REVIEW.md, 2026-12-10; 18/24, nothing blocks the release)

- Part Deleted cuts the file name of a deleted footprint (the folders should give way); the `: Deleted` suffix can go.
- The step window's open Show/Hide button is drawn in the accent colour beside the default Close.
- `Added · 1 rule` in Commit Changes reads better as `Added · breaks 1 rule`; a disabled Commit button could carry its reason as a tooltip.
- Git's own output box of the step window is open after a success and shows Git's words.
- Table headers are centred in some windows and left-aligned in others; the Undo question leaves much empty room; the Files deleted rows are spaced wider than Files kept.
- The owner's wishes after the hand test: Pull above Push in the Git menu; branches and merging.
  status: open
