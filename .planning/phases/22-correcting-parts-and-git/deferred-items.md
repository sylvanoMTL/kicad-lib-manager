# Deferred items found while drawing the User Guide pictures (plan 22-24)

Found in the real windows while they were drawn; none was caused by the picture work, so none was fixed there.

1. **Commit Changes at its minimum width hides the part names.** The Library column is fixed at 200 px and the Status column
   at 120 px, the Part column stretches, and the left panel may be as narrow as 380 px (`_LEFT_MINIMUM`): at the window's
   minimum size (760 px) the Part column is about 55 px wide and shows a tick box and no name. At the opening size (900 px) it
   is fine. The pictures use an 840 px window. A fix would give the Part column a minimum width (or raise `_LEFT_MINIMUM`).
2. **The Part Deleted window lists the library file twice when the last part of a library is deleted** (`Custom/Symbols/...:
   Deleted NE555P` and `Custom/Symbols/...: Deleted`). Both lines are true, but a reader sees the same file twice.
3. **The first-run window has a tall empty band under its heading** (about 60 px) before the grey sentence; the layout
   gives the heading row the height of the sentence.
4. **The app's own Git processes read the machine's system-wide Git settings** (`gitops._env` strips every `GIT_*` variable,
   `GIT_CONFIG_NOSYSTEM` and `GIT_CONFIG_SYSTEM` included), for example `core.autocrlf=true` of Git for Windows. Only the
   account's settings (the home folder) can be moved away from a run, which the pictures do. It is why the sample files of
   the pictures are written with Windows line ends: with LF files `cat-file --filters` gave the other line ends and the part
   looked "not committed yet".
