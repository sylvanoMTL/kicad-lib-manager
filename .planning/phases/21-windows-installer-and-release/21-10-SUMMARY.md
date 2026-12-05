---
phase: 21-windows-installer-and-release
plan: 10
subsystem: packaging
tags: [nsis, installer, uninstaller, nuitka, upgrade, uninstall-list]

requires:
  - phase: 21-windows-installer-and-release
    provides: "21-07 packaging/installer.nsi and its text tests; 21-09 the Nuitka build script that writes dist/KiCadLibraryManager"
provides:
  - "scripts/build_installer.py: uninstall_list_for, uninstall_list_text and write_uninstall_list; build/uninstall-files.nsh written from the compiled app folder just before makensis and passed as /DUNINSTALL_LIST=<absolute path>"
  - "packaging/installer.nsi: the uninstaller deletes exactly the listed files and removes the listed folders non-recursively; an upgrade or repair first runs the installed uninstaller silently in place, and a desktop shortcut the user had is made again"
affects: [21-11, 21-12]

plan_head_before: 365be867077a41e45eefdc81ef66ae11269958c6
plan_head_after: 112b6ac0c1d3a0401dcb2aad66085cacbf1d3bd0

actuals:
  tokens: 28000
  tasks: 2
  commits: 2

tech-stack:
  added: []
  patterns:
    - "the build turns the compiled folder into NSIS text through one pure function (uninstall_list_for) that refuses names NSIS cannot take safely, so no file name of the build can become an NSIS command"
    - "a flat app folder is upgraded by letting the installed version's own uninstaller remove exactly the files it wrote (ExecWait of uninstall.exe /S _?=$INSTDIR) before the new files are written"

key-files:
  created: []
  modified:
    - scripts/build_installer.py
    - packaging/installer.nsi
    - tests/test_build_installer.py
    - tests/test_installer_text.py

key-decisions:
  - "NSIS_UNSAFE also refuses `*` and `?` (the plan's set was control characters, `$`, a double quote and a backtick): Delete takes wildcards, so a name holding them must stop the build"
  - "The generator also lists folders that hold no file (an empty folder of the compiled app gets its RMDir), and an app folder with no file at all is the BuildError"
  - "uninstall_list_for(files, folders) is the pure core so the double-quote, control-character and wildcard refusals are tested without creating such a file name (Windows cannot)"
  - "The installer remembers a desktop shortcut before the old uninstaller runs and recreates it through the same CreateDesktopShortcut function, so a fresh silent install still makes none"

patterns-established:
  - "ExecWait occurs once in the installer and is the installed uninstaller's silent in-place run (pinned by test_no_bundled_git)"
  - "The install section holds no RMDir at all; the only recursive deletes in the scripts are the two settings folders after a Yes"

requirements-completed: [PKG-02, PKG-01]

coverage:
  - id: D1
    description: "The build writes build/uninstall-files.nsh from the compiled app folder (one Delete per file, one non-recursive RMDir per folder, deepest first) before makensis and passes it as /DUNINSTALL_LIST; an unsafe name or an empty app folder stops the build with one line and exit 1; --no-installer writes no list"
    requirement: PKG-01
    verification:
      - kind: unit
        ref: "tests/test_build_installer.py#test_uninstall_list_deletes_every_file_and_folder"
        status: pass
      - kind: unit
        ref: "tests/test_build_installer.py#test_uninstall_list_refuses_an_unsafe_name"
        status: pass
      - kind: unit
        ref: "tests/test_build_installer.py#test_uninstall_list_refuses_an_empty_folder"
        status: pass
      - kind: unit
        ref: "tests/test_build_installer.py#test_makensis_gets_the_uninstall_list"
        status: pass
      - kind: unit
        ref: "tests/test_build_installer.py#test_no_installer_writes_no_uninstall_list"
        status: pass
    human_judgment: false
  - id: D2
    description: "The uninstaller deletes only the listed files and removes the listed folders non-recursively; no recursive delete near the install folder; settings and backups only after a Yes"
    requirement: PKG-02
    verification:
      - kind: unit
        ref: "tests/test_installer_text.py#test_uninstall_list_is_included_once_in_the_uninstall_section"
        status: pass
      - kind: unit
        ref: "tests/test_installer_text.py#test_no_recursive_delete_outside_the_app_folders"
        status: pass
      - kind: unit
        ref: "tests/test_installer_text.py#test_settings_are_removed_only_after_yes"
        status: pass
    human_judgment: false
  - id: D3
    description: "An upgrade or repair lets the installed uninstaller remove its files first (silent, in place, settings kept), writes the program files, recreates a desktop shortcut the user had, and writes the registry version last"
    requirement: PKG-02
    verification:
      - kind: unit
        ref: "tests/test_installer_text.py#test_upgrade_writes_files_before_the_version"
        status: pass
      - kind: unit
        ref: "tests/test_installer_text.py#test_upgrade_runs_the_old_uninstaller_silently_in_place"
        status: pass
      - kind: unit
        ref: "tests/test_installer_text.py#test_upgrade_keeps_a_desktop_shortcut"
        status: pass
      - kind: unit
        ref: "tests/test_installer_text.py#test_no_bundled_git"
        status: pass
      - kind: unit
        ref: "tests/test_installer_text.py#test_no_bundle_folder_is_named"
        status: pass
    human_judgment: false
  - id: D4
    description: "installer.nsi compiles with makensis /V2 /WX (no warning) on a stand-in app folder in the system temp folder, and the setup file was never run"
    requirement: PKG-01
    verification:
      - kind: other
        ref: "makensis /V2 /WX /DAPPVERSION=3.0.0 /DDISTDIR=<stand-in> /DOUTDIR=<stand-in>/out /DUNINSTALL_LIST=<stand-in list> installer.nsi: exit 0, setup file 277049 bytes (4 stand-in files), folder deleted"
        status: pass
    human_judgment: false
  - id: D5
    description: "That the real upgrade removes the old build's files, keeps the settings and leaves only uninstall.exe behind (Assumption A16: ExecWait with _?= returns after the old uninstaller finished) on a real Windows account"
    verification: []
    human_judgment: true
    rationale: "The installer and uninstaller must never run on this account; the CI installer check of the release workflow (plan 21-12's dry run) is what proves A16"

duration: 40min
completed: 2026-12-05
status: complete
---

# Phase 21 Plan 10: Installer and uninstaller for Nuitka's flat folder Summary

**The build writes an uninstall list from the compiled folder (one Delete per file, non-recursive RMDir per folder, unsafe names refused) and installer.nsi removes exactly those files; an upgrade or repair runs the installed uninstaller silently in place first and brings back the user's desktop shortcut.**

## Performance

- **Duration:** about 40 min
- **Completed:** 2026-12-05
- **Tasks:** 2 (Task 1 tracer, Task 2 auto, both TDD: tests written and seen failing first)
- **Files modified:** 4

## Accomplishments

- `scripts/build_installer.py`: `uninstall_list_text(app_dir)` and `write_uninstall_list(app_dir, target)` on top of the pure `uninstall_list_for(files, folders)`; the list goes to `build/uninstall-files.nsh` (git-ignored with `build/`) in step 6, only when the installer is built, and makensis gets `/DUNINSTALL_LIST=<absolute path>` right after `/DOUTDIR=`. The relative paths are written with backslashes by joining their parts (concatenation, no f-string with a backslash before a brace).
- Refusals, all `BuildError` code 1 with one line: the app folder holds no file, or a name holds a control character, `$`, a double quote, a backtick, `*` or `?`.
- `packaging/installer.nsi`: the fourth guard `!ifndef UNINSTALL_LIST`; `Section "Uninstall"` keeps `Delete "$INSTDIR\${APP_EXE}"`, then `!include "${UNINSTALL_LIST}"`, then `Delete "$INSTDIR\uninstall.exe"`, the shortcuts, the plain `RMDir "$INSTDIR"`, the two keys and the settings question as before.
- `Section "Install"` order: `Call RememberDesktopShortcut`, the guarded `ExecWait '"$INSTDIR\uninstall.exe" /S _?=$INSTDIR'` and `Delete "$INSTDIR\uninstall.exe"`, `File /r`, `WriteUninstaller`, the Start menu shortcut, the desktop shortcut again when it was there, the keys, then `DisplayVersion` and `Version` last. The install section no longer holds any `RMDir`; the header comment names the flat Nuitka folder, and neither installer script holds the old bundle folder's or tool's name any more.
- Stand-in compile: `makensis /V2 /WX` (NSIS 3.12) on a folder of four files in the system temp folder, exit 0, no warning, setup file 277,049 bytes, folder deleted afterwards; the setup file and the uninstaller were never started (`reg query "HKCU\Software\KiCadLibraryManager"` finds nothing).

## Task Commits

1. **Task 1: build writes the uninstall list, the uninstaller deletes exactly those files** - `821c2ba` (feat)
2. **Task 2: upgrade and repair run the installed uninstaller first and keep a desktop shortcut** - `112b6ac` (feat)

Each task's tests were written first and run red (missing `uninstall_list_*` functions and missing installer lines; the installer-text asserts failed on the old recursive delete), then made green; the plan type is `execute`, so each task is one commit.

**Plan metadata:** the docs commit that holds this SUMMARY, STATE.md, ROADMAP.md, REQUIREMENTS.md and state.json.

## Tests added or changed

- `tests/test_build_installer.py`: new `test_uninstall_list_deletes_every_file_and_folder`, `test_uninstall_list_lists_an_empty_folder_too`, `test_uninstall_list_refuses_an_unsafe_name` (six names), `test_uninstall_list_refuses_a_dollar_in_a_real_file_name`, `test_uninstall_list_refuses_an_empty_folder`, `test_write_uninstall_list_writes_utf8_with_unix_line_ends`, `test_makensis_gets_the_uninstall_list`, `test_no_installer_writes_no_uninstall_list`, `test_an_unsafe_compiled_file_name_stops_the_build_before_makensis`; `test_build_runs_every_step_in_order` pins the new argument; the fake runner records whether the list existed at the makensis call and its text.
- `tests/test_installer_text.py`: `OLD_UNINSTALLER_RUN`; `ALLOWED_RECURSIVE_DELETES` keeps the two settings folders; changed `test_version_comes_from_the_command_line` (four guards), `test_finish_page_ticks`, `test_upgrade_writes_files_before_the_version`, `test_no_recursive_delete_outside_the_app_folders`, `test_no_bundled_git`; new `test_uninstall_list_is_included_once_in_the_uninstall_section`, `test_upgrade_runs_the_old_uninstaller_silently_in_place`, `test_upgrade_keeps_a_desktop_shortcut`, `test_no_bundle_folder_is_named`.
- Quick gate (`pytest -x -q`): 6708 passed, 4 skipped (symlink privilege and real-KiCad-config skips), 43 corpus tests deselected, 121 s, green on the first run.

## Decisions Made

See `key-decisions` above. The `*` and `?` additions and the empty-folder RMDir are small hardening beyond the plan's wording (Rule 2); the plan's set is a subset of what is refused.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical] NSIS_UNSAFE also refuses `*` and `?`**
- **Found during:** Task 1
- **Issue:** the plan's regex lets a name with a wildcard through, and `Delete` takes wildcards, which the plan's own rule forbids in the list ("no line holds `*`")
- **Fix:** `NSIS_UNSAFE = re.compile(r'[\x00-\x1f$"`*?]')`; a test case per name
- **Files modified:** scripts/build_installer.py, tests/test_build_installer.py
- **Committed in:** 821c2ba

**2. [Rule 2 - Missing critical] Folders that hold no file are listed too**
- **Found during:** Task 1
- **Issue:** `File /r` can create an empty folder, which a list built only from files' parents would leave behind after an uninstall
- **Fix:** `uninstall_list_text` passes every directory it finds to `uninstall_list_for`, which adds an `RMDir` for it
- **Files modified:** scripts/build_installer.py, tests/test_build_installer.py (`test_uninstall_list_lists_an_empty_folder_too`)
- **Committed in:** 821c2ba

**Total deviations:** 2 auto-fixed (both Rule 2, hardening). **Impact on plan:** none on the contract; the generator refuses and lists a little more than the plan said.

## Issues Encountered

- My first scripted edits mangled backslash escapes (a non-raw Python string inside a heredoc turned `\x00` into real control characters and `\\` into one backslash). The affected file was reverted before anything was committed and the edits were redone with the Edit tool; nothing wrong reached a commit.
- The gate did not stop on any timing test.

## Known Stubs

None.

## Threat Flags

None. The threats of the plan are covered: T-21-56 by the generator refusals and tests, T-21-57 by the non-recursive list and the missing `RMDir /r` near `$INSTDIR`, T-21-59 by the silent `/S` run whose settings question takes `/SD IDNO`, T-21-31 by compiling only on a stand-in folder.

## User Setup Required

None.

## Next Phase Readiness

- 21-11 (final checks) can run the whole chain: the first real run writes `build/uninstall-files.nsh` from the real Nuitka folder.
- Assumption A16 (the silent in-place `ExecWait` returns after the old uninstaller is done and leaves only `uninstall.exe`) is proven only by the CI installer check of the release workflow; the installer was never run here.
- The 3.0.0 `uninstall.exe` is what every later upgrade runs, so this contract must stay compatible after the release.

## Self-Check: PASSED

- Files exist: scripts/build_installer.py, packaging/installer.nsi, tests/test_build_installer.py, tests/test_installer_text.py (all four modified, LF).
- Commits exist: 821c2ba and 112b6ac.
- Acceptance greps: `def uninstall_list_text` 1, `/DUNINSTALL_LIST=` 1, `!include "${UNINSTALL_LIST}"` 1, `ExecWait ... /S _?=` 1, `RememberDesktopShortcut` 2, `_internal` 0; the three D-08 text tests pass; both automated commands pass; `reg query "HKCU\Software\KiCadLibraryManager"` finds nothing.
