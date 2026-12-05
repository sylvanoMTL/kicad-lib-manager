---
phase: 21-windows-installer-and-release
plan: 07
subsystem: packaging
tags: [nsis, installer, uninstaller, per-user, git-detection, mutex, text-tests]

requires:
  - phase: 21-windows-installer-and-release
    provides: "21-02 running_marker.MUTEX_NAME; 21-04 gitops.installed_git order and catalog.ops.GIT_DOWNLOAD_URL; 21-06 build_installer.py makensis argv (/DAPPVERSION /DDISTDIR /DOUTDIR, cwd packaging/)"
provides:
  - "packaging/installer.nsi: the per-user installer and uninstaller (LF; APPVERSION, DISTDIR and OUTDIR from the command line)"
  - "packaging/detect.nsh: DetectGit, IsAppRunning / un.IsAppRunning, MUTEX_NAME, VersionCompare include"
  - "tests/test_installer_text.py: 16 text tests of every installer rule, comments stripped"
affects: [21-08, 21-09, 21-11]

plan_head_before: 6041a7f5f740a4ec139da42804c136d39bf7eca3
plan_head_after: dc4ed590b17884b41db38fd2e7c6e5422e2ef1da

actuals:
  tokens: 7450
  tasks: 2
  commits: 2

tech-stack:
  added: []
  patterns:
    - "NSIS rules pinned as text tests with comment lines and ` ;` trailers removed, so a commented-out line cannot satisfy a check; cross-checked against the app's own constants (mutex name, Git link, gitops.installed_git order)"
    - "one macro defines the running check twice (IsAppRunning and un.IsAppRunning) because the uninstaller can only call un. functions"

key-files:
  created:
    - packaging/installer.nsi
    - packaging/detect.nsh
    - tests/test_installer_text.py
  modified: []

key-decisions:
  - "Exit codes as written: 4 a newer version is installed (silent answer OK), 5 the app is running (silent answer Cancel); to be confirmed by the CI installer check (Assumption A4)"
  - "Registry contract as written: HKCU Software\\KiCadLibraryManager holds InstallDir, GitAtInstall and Version; HKCU Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\KiCadLibraryManager holds DisplayName, Publisher, InstallLocation, DisplayIcon, UninstallString, QuietUninstallString, URLInfoAbout, NoModify, NoRepair, EstimatedSize and, last, DisplayVersion; the app key Version is the very last write"
  - "The settings question names %APPDATA%\\KiCadExtLibManager and %LOCALAPPDATA%\\KiCadExtLibManager and is asked only when one exists; the removal sits behind an IDYES jump, with No as default and silent answer"
  - "The `KICAD_` variable check of test_nothing_touches_kicad_or_a_collection is case-sensitive (and also matches KICAD<n>_): the icon path ..\\kicad_lib_manager\\resources legitimately holds the lower-case form, so the plan's case-insensitive reading would reject the script"

requirements-completed: [PKG-02, PKG-03]

coverage:
  - id: D1
    description: "The installer and the detection include compile without a warning (makensis /WX, NSIS 3.12) into KiCad-Library-Manager-3.0.0-setup.exe (276826 bytes) from a stand-in app folder; the file was deleted with the folder and never started"
    requirement: PKG-02
    verification:
      - kind: other
        ref: "makensis /V2 /WX /DAPPVERSION=3.0.0 /DDISTDIR=<stand-in> /DOUTDIR=<stand-in> installer.nsi (exit 0, file written)"
        status: pass
    human_judgment: false
  - id: D2
    description: "Per user (no admin, HKCU only, LOCALAPPDATA Programs, Start menu shortcut, registered uninstaller with all values), upgrade in place, repair on the same version, numeric downgrade refusal, running check before anything is touched, files before version writes"
    requirement: PKG-02
    verification:
      - kind: unit
        ref: "tests/test_installer_text.py#test_per_user_install"
        status: pass
      - kind: unit
        ref: "tests/test_installer_text.py#test_uninstall_key_values"
        status: pass
      - kind: unit
        ref: "tests/test_installer_text.py#test_running_check_comes_first"
        status: pass
      - kind: unit
        ref: "tests/test_installer_text.py#test_downgrade_is_refused_numerically"
        status: pass
      - kind: unit
        ref: "tests/test_installer_text.py#test_upgrade_writes_files_before_the_version"
        status: pass
    human_judgment: false
  - id: D3
    description: "The uninstaller deletes only what the installer wrote, never recursively outside _internal and the two settings folders, asks before removing settings (No default and silent answer), removes only its two keys and shortcuts, and names neither KiCad's settings nor a collection"
    requirement: PKG-02
    verification:
      - kind: unit
        ref: "tests/test_installer_text.py#test_no_recursive_delete_outside_the_app_folders"
        status: pass
      - kind: unit
        ref: "tests/test_installer_text.py#test_settings_are_removed_only_after_yes"
        status: pass
      - kind: unit
        ref: "tests/test_installer_text.py#test_uninstaller_removes_its_own_keys_and_shortcuts"
        status: pass
      - kind: unit
        ref: "tests/test_installer_text.py#test_nothing_touches_kicad_or_a_collection"
        status: pass
    human_judgment: false
  - id: D4
    description: "The Git page appears only when Git is not found, explains what needs Git, links the same address as the app, lets Next continue and Cancel stop; the detection order equals gitops.installed_git; the mutex name equals the app's; no Git is bundled"
    requirement: PKG-03
    verification:
      - kind: unit
        ref: "tests/test_installer_text.py#test_git_detection_order_matches_the_app"
        status: pass
      - kind: unit
        ref: "tests/test_installer_text.py#test_git_page_explains_links_and_continues"
        status: pass
      - kind: unit
        ref: "tests/test_installer_text.py#test_mutex_name_is_the_apps"
        status: pass
      - kind: unit
        ref: "tests/test_installer_text.py#test_no_bundled_git"
        status: pass
    human_judgment: false
  - id: D5
    description: "The installer and uninstaller behave as written on a real Windows account (silent install, upgrade, downgrade refusal, exit codes 4 and 5, settings question, Git-missing path)"
    requirement: PKG-02
    verification: []
    human_judgment: true
    rationale: "The compiled installer must never run on the owner's account; its behaviour is checked by the CI installer check (plan 21-09) and the owner's hand test (plan 21-11)"

duration: 25 min
completed: 2026-12-05
status: complete
---

# Phase 21 Plan 07: The per-user installer and uninstaller Summary

**`packaging/installer.nsi` and `packaging/detect.nsh` compile cleanly (NSIS 3.12, `/WX`) into `KiCad-Library-Manager-<version>-setup.exe`: a per-user install with Start menu shortcut and registered uninstaller, in-place upgrade, repair, numeric downgrade refusal, a running-app check before anything is touched, an advisory Git page, and an uninstaller that deletes only its own files and asks before touching settings; 16 text tests pin every rule; nothing was installed or run**

## Performance

- **Duration:** about 25 min
- **Completed:** 2026-12-05
- **Tasks:** 2
- **Files:** 3 created (packaging/installer.nsi, packaging/detect.nsh, tests/test_installer_text.py), none modified

## Accomplishments

- **Pages, in order:** welcome (text: installs for this Windows account only, needs no administrator rights, never changes KiCad's settings and never creates, changes or removes a library collection), licence (`..\LICENSE`), directory, the custom Git page (skipped with `Abort` when Git was found), instfiles, finish with the `Start KiCad Library Manager` tick (on) and the `Create a desktop shortcut` tick (off, through the SHOWREADME slot and `CreateDesktopShortcut`). Uninstaller pages: confirm and instfiles. A silent install shows no page, so it starts nothing and makes no desktop shortcut.
- **Start (`.onInit`):** `SetShellVarContext current`; the running loop first (`OpenMutexW` on `Local\KiCadLibraryManager.Running`; Retry/Cancel `KiCad Library Manager is running. Close it, then choose Retry.`, silent answer Cancel, exit code 5); then the installed `Version` from `HKCU\Software\KiCadLibraryManager`, `${VersionCompare} "<installed>" "${APPVERSION}"`: result 1 (installed is newer) refuses with `KiCad Library Manager <installed> is installed, which is newer than this installer (<this>). This installer does not replace a newer version. Uninstall it first if you want this version.` (silent answer OK, exit code 4); 0 (repair) and 2 (upgrade) continue without a question; then `DetectGit` into `$GitPath` / `$GitSource`.
- **Install section:** removes `$INSTDIR\_internal` (the only recursive delete), `File /r "${DISTDIR}\*.*"`, `WriteUninstaller`, the Start menu shortcut, `InstallDir` and `GitAtInstall` (the found source `PATH | HKCU | HKLM | ProgramFiles | LocalAppData`, or `not found`), the uninstall key values with `EstimatedSize` from `${GetSize}`, and last `DisplayVersion` then `Version`, so an interrupted upgrade shows the old version and running the installer again repairs it.
- **Git page** (only when Git is not found): heading `Git for Windows was not found`; text that KiCad Library Manager installs and runs without Git, that its library catalog downloads and the Commit steps need Git for Windows, to install it from the link now or later, then start the app again; Next continues, Cancel stops without installing anything; the link is `https://git-scm.com/download/win` (equal to `catalog.ops.GIT_DOWNLOAD_URL`, test-pinned) and opens with `ExecShell "open"`. Git is never bundled or installed.
- **Detection order** (`DetectGit`): PATH (`SearchPath`), then with `SetRegView 64` HKCU then HKLM `Software\GitForWindows` InstallPath (only an existing `cmd\git.exe` counts), then `$PROGRAMFILES64\Git\cmd\git.exe`, then `$LOCALAPPDATA\Programs\Git\cmd\git.exe`; `SetRegView default` again before it returns. A test calls the real `gitops.installed_git` with fakes and compares its order.
- **Uninstaller:** `un.onInit` runs the same running check (`Call un.IsAppRunning`, exit code 5). The section deletes the exe, `_internal`, `uninstall.exe` and the two shortcuts, then a plain `RMDir "$INSTDIR"` (a folder that still holds anything stays), then its two registry keys. Only when `%APPDATA%\KiCadExtLibManager` or `%LOCALAPPDATA%\KiCadExtLibManager` exists it asks `Also remove your KiCad Library Manager settings, saved scans and backups?`, naming both folders and saying `Your library collections and KiCad's own settings are never removed.`; No is the default button and the silent answer; only a Yes jumps to the removal of exactly those two folders.
- **Compile check:** NSIS v3.12, `makensis /V2 /WX /DAPPVERSION=3.0.0 ...` on a stand-in folder (one-byte exe and `_internal/stand-in.txt`) exit 0, no warning, setup file 276826 bytes; the stand-in folder and the setup file were deleted and never started. `reg query HKCU\Software\KiCadLibraryManager` finds nothing (nothing was installed).
- **Tests:** 16 in `tests/test_installer_text.py`, no skip. RED first: all 16 failed on `packaging/installer.nsi must exist` before the scripts existed; GREEN after. A mutation pass of 12 edits to the scripts (SD answer, recursive delete of the install folder, admin level, error level, swapped compare arguments, mutex name, an extra last write, a bundled `File`, a call before the running check, a Goto that always removes settings, exit code, Git source label) was killed by the tests every time.

## Task Commits

1. **Task 1 (tracer): installer and detection include** - `1a0bbb3` (feat)
2. **Task 2: text checks of every installer rule** - `dc4ed59` (test)

Tracer feedback gate: the compile command was re-run end to end after the commit and passed (and again after the tests), so expansion (Task 2) continued.

## TDD Note

The plan is `type: execute` (task 2 carries `tdd="true"`), not `type: tdd`, so no RED/GREEN commit pair is required. The tests were written and run RED before the scripts and then committed with them in the plan's task order (scripts first, tests second); the RED evidence is the 16 failures on the missing scripts quoted above.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug in the plan's check] The `KICAD_` forbidden string is case-sensitive**
- **Found during:** Task 2 (test_nothing_touches_kicad_or_a_collection)
- **Issue:** the plan asks for a case-insensitive `KICAD_` check, but the icon path `..\kicad_lib_manager\resources\app_icon.ico` in both scripts legitimately contains `kicad_`
- **Fix:** the test matches the upper-case variable form (`KICAD_`, `KICAD<n>_`) case-sensitively, keeps `kicad_common`, `\kicad\`, `documents\kicad`, `3rdparty` case-insensitive, and asserts that `kicad_lib_manager` occurs exactly twice (MUI_ICON and MUI_UNICON)
- **Files modified:** tests/test_installer_text.py
- **Commit:** dc4ed59

**2. [Rule 3 - Blocking] Task 1's acceptance grep for the OutFile line does not match as written**
- **Found during:** Task 1 acceptance run
- **Issue:** `grep -c 'OutFile "${OUTDIR}\\KiCad-...'` (basic regex) prints 0 even though the line is present
- **Fix:** none needed in the script; the line is checked with `grep -cF` (fixed string, prints 1) and by `test_name_is_kicad_library_manager`
- **Commit:** 1a0bbb3

**3. [Rule 3 - Blocking] The new Git-order test needed the conftest guard**
- **Found during:** Task 2
- **Issue:** the autouse fixture replaces `gitops.installed_git` with a stand-in returning None in every test
- **Fix:** the test takes `_no_installed_git` and calls its `.real` with a fake registry reader, environment and file check
- **Commit:** dc4ed59

---

**Total deviations:** 3 (1 plan-check reading, 2 blocking, none changing behaviour)
**Impact on plan:** none on the installer; the tests are as strict as the plan asks.

## Issues Encountered

None beyond the deviations. The exit codes 4 and 5 and the silent-uninstall behaviour are unverified until the CI installer check (plan 21-09).

## Known Stubs

None.

## Threat Flags

None: both scripts write only under HKCU, `$LOCALAPPDATA\Programs`, the Start menu and the desktop shortcut, and delete only `_internal`, the exe, `uninstall.exe` and, after a Yes, the two settings folders; nothing names KiCad's settings or a collection.

## Next Phase Readiness

- 21-08 can build the real installer with `scripts/build_installer.py` (the makensis argv matches); 21-09's CI check reads `HKCU\Software\KiCadLibraryManager` `GitAtInstall` and `Version`, expects exit code 4 for a downgrade and 5 for a running app, and runs the uninstaller with `_?=<dir>`.
- Never run the compiled installer or uninstaller on the owner's account; installs happen on the CI runner (21-09) and in the owner's test account (21-11).

## Self-Check: PASSED

- packaging/installer.nsi, packaging/detect.nsh, tests/test_installer_text.py exist; commits `1a0bbb3` and `dc4ed59` are ancestors of HEAD.
- `pytest tests/test_installer_text.py -n 0`: 16 passed. Quick gate: 6646 passed, 4 skipped (all four skips are symlink and real-config skips of other modules).
- Compile command passes; `reg query HKCU\Software\KiCadLibraryManager` finds nothing.
