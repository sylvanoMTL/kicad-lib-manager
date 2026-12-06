---
phase: 21-windows-installer-and-release
plan: 13
subsystem: docs
tags: [readme, user-guide, release-checklist, claude-md, smartscreen, smart-app-control, nuitka]

requires:
  - phase: 21-windows-installer-and-release
    provides: "21-11 the measured first real build (installer about 23 MB, app folder about 87 MB, 8.5 minutes); 21-12 the release workflow, the CI-only installer check, the release notes template and the build flags"
provides:
  - "README Install: the installer route first (download, Get-FileHash, SmartScreen, Smart App Control, Git, updating, uninstalling), the source route kept"
  - "packaging/RELEASE-CHECKLIST.md: the D-05 hand test in a new local Windows account and the release steps"
  - "User Guide page Installing and Updating (key installing, 2.1) with six sections; Requirements, How to Run and Roadmap brought up to date"
  - "CLAUDE.md for the shipped phase: structure, About, New version, Git missing at start, --selftest, a Building and Releasing section"
  - "PKG-01 and Phase 21 success criterion 1 say Nuitka standalone"
affects: [21-14, 21-15]

plan_head_before: 6d9938eded7c6671d2542c3d1192927944bc6f05
plan_head_after: bb677513c89d89be9b85d8c2c23f8fa24e141e5f

actuals:
  tokens: 21000
  tasks: 3
  commits: 6

tech-stack:
  added: []
  patterns:
    - "docs pinned by tests: token checks on named README and CLAUDE.md sections, so a doc statement that code depends on cannot drift"

key-files:
  created:
    - packaging/RELEASE-CHECKLIST.md
  modified:
    - README.md
    - CLAUDE.md
    - tests/README.md
    - tests/test_docs_split.py
    - tests/test_help_dialog.py
    - kicad_lib_manager/widgets/help_dialog.py
    - .planning/REQUIREMENTS.md
    - .planning/ROADMAP.md

key-decisions:
  - "The docs state only what is built: nothing says a release exists or that release.yml or check_installer.py has run on GitHub; the checklist tells the owner to run the dry run first"
  - "The Git line is described as an amber log line with no dialog, and the New version notice as an info line plus a Help item that opens the release page; both are pinned by tests as never a download and never a dialog"
  - "PKG-02, PKG-05 and PKG-06 stay Pending: this plan writes the docs, the real runs are plans 21-14 and 21-15"

requirements-completed: []

coverage:
  - id: D1
    description: "A user can go from the README to a checked, running, updatable install: the SHA-256 check comes before the SmartScreen and Smart App Control steps, the Git page, updating through Help > Download Version and the new installer, uninstalling that keeps settings unless Yes"
    requirement: PKG-05
    verification:
      - kind: unit
        ref: "tests/test_docs_split.py::test_readme_install_starts_with_the_installer"
        status: pass
    human_judgment: true
    rationale: "The SmartScreen and Smart App Control wording is the planner's draft; the owner reads it at the release checkpoint of plan 21-15"
  - id: D2
    description: "The README names the Nuitka build command, NSIS 3.12, Visual Studio Build Tools 2022 with the C++ workload, the hash-pinned build-env and the one hash-checked Dependency Walker download"
    requirement: PKG-01
    verification:
      - kind: unit
        ref: "tests/test_docs_split.py::test_readme_names_the_build_command"
        status: pass
    human_judgment: false
  - id: D3
    description: "The release checklist holds every D-05 hand-test step in a new local Windows account plus the release steps, and never promises that a release can be replaced"
    requirement: PKG-02
    verification:
      - kind: unit
        ref: "tests/test_docs_split.py::test_release_checklist_holds_the_d05_hand_test and test_docs_hold_no_workstation_path (checklist and release notes)"
        status: pass
    human_judgment: true
    rationale: "The hand test itself is the owner's; nothing here ran it"
  - id: D4
    description: "The User Guide page Installing and Updating covers install, the check, Windows warnings, Git (the amber line that begins Git was not found.), updating and uninstalling, and says the app never downloads or installs anything itself; Requirements, How to Run and the Roadmap no longer promise an executable or name a freeze tool"
    requirement: PKG-06
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py::test_installing_page_covers_install_update_and_git, test_requirements_say_the_installer_needs_no_python, test_roadmap_no_longer_promises_an_executable, test_help_outline_numbers_follow_the_menu_order, test_section_keys_are_unchanged_by_the_menu_regroup"
        status: pass
    human_judgment: false
  - id: D5
    description: "CLAUDE.md describes the shipped phase and its build and release rules, neither README.md nor CLAUDE.md names PyInstaller, and the planning record says Nuitka standalone"
    requirement: PKG-01
    verification:
      - kind: unit
        ref: "tests/test_docs_split.py::test_claude_md_names_the_installer, test_claude_md_build_section_states_the_rules, test_docs_name_no_pyinstaller, test_claude_md_sections, test_claude_md_git_workflow"
        status: pass
    human_judgment: false

duration: 15min
completed: 2026-12-06
status: complete
---

# Phase 21 Plan 13: Install, update, build and release documentation Summary

**The README now leads a new user from download to a SHA-256-checked, running and updatable install (SmartScreen and Smart App Control spelled out), the User Guide gains the page Installing and Updating, packaging/RELEASE-CHECKLIST.md holds the D-05 hand test and the release steps, and CLAUDE.md describes the Nuitka build, the installer and the tag-triggered release, each pinned by a docs test.**

## Performance

- **Duration:** about 15 min of work (start about 10:14Z, end 10:30Z); the quick gate took 104 s
- **Tasks:** 3 (a tracer and two auto tasks, all with tests first)
- **Files:** 1 created, 8 modified (414 lines added, 15 removed)
- **Commits:** 6 (measured: three RED test commits, `f3e4363`, `5cb3b03`, `cf151c3`, and three content commits, `ac35760`, `af45e2f`, `bb67751`), plus the docs commit that holds this SUMMARY

## Accomplishments

- **README.md** (`## Install`): `### With the installer (Windows)` with the three numbered steps (download `KiCad-Library-Manager-<version>-setup.exe` and its `.sha256` from the releases page; `Get-FileHash ... -Algorithm SHA256`; run it: per user, no administrator rights, `%LOCALAPPDATA%\Programs\KiCad Library Manager`, Start menu, asks about starting the app and a desktop shortcut), then Windows warnings (check the hash first; SmartScreen More info, Run anyway; Smart App Control has no Run anyway, must be off or use the source route), Git for Windows, Updating (the log line and Help > Download Version X.Y.Z... open the page, the app never downloads or installs anything itself, run the new installer over the old one), Uninstalling (No by default, never a collection or KiCad's settings). `### From source` keeps today's text and commands unchanged. `## Development` gained the build command, its prerequisites (NSIS 3.12 or newer, Visual Studio Build Tools 2022 with the Desktop development with C++ workload, the hash-pinned `build-env`, the one Dependency Walker download kept only on a SHA-256 match), `--no-installer`, `--clean`, the outputs in `dist` and the tag rule.
- **packaging/RELEASE-CHECKLIST.md** (new): `## Before the first release: the hand test (D-05)` (prepare: the full gate, a local build, the `gh workflow run release.yml --ref main` dry run, Smart App Control checked off first, a new local Windows user account; eleven steps each with what you should see, including the no-console-window check, the blank-window report for the missing software OpenGL library, `Showing the saved scan`, the Retry upgrade with a second build, uninstalling with No and removing the test account) and `## Releasing a version` (version, gate, push, tag `v3.0.0`, watch, check the assets with `Get-FileHash`, optional Defender or VirusTotal scan, an existing release never replaced).
- **User Guide**: `HELP_PAGES["installing"]` "Installing and Updating", the first child of Getting Started, menu number 2.1 (Requirements moves to 2.2, How to Run to 2.3). Sections: Install, Check the download, Windows warnings, Git for Windows, Updating, Uninstalling. The Git section quotes the start of the real D-04 line (`Git was not found.`), says the log shows it as one amber line and that no message box opens. Requirements says the installed app needs no Python and keeps Python 3.14 and PySide6 under "From source"; How to Run names the Start menu entry first; the Roadmap drops the executable item (no freeze-tool name is left in the guide) and links the tool repository.
- **CLAUDE.md**: the structure (`_version.py`, `notices.py`, `release_check.py`, `running_marker.py`, `selftest.py`, `packaging/`, `build_installer.py`, `check_installer.py`, `requirements-build.txt`, `release.yml`), a Python Environment line for `build-env/`, the `--selftest` paragraph, GUI Behavior bullets About, New version and Git missing at start, and the new section `## Building and Releasing` (command and outputs, prerequisites, flags and the exit codes 0, 1 and 2, the installer's rules, the tag rule and the dry run, `check_installer.py` on the CI runner only, the installer never started by a test). The Git Workflow CI line names `release.yml` for tags only. The Project Overview names the app KiCad Library Manager and says the internal identifiers stay.
- **Planning record**: PKG-01 and Phase 21 success criterion 1 now read "(Nuitka standalone)". **tests/README.md** says the installer is never run by a test.

## Task Commits

1. **Task 1 (tracer): README and the release checklist** - `f3e4363` (test, RED: four failing docs tests), `ac35760` (docs, GREEN)
2. **Task 2: the User Guide page** - `5cb3b03` (test, RED: five failing tests), `af45e2f` (feat, GREEN)
3. **Task 3: CLAUDE.md, tests/README.md and the planning record** - `cf151c3` (test, RED: four failing tests), `bb67751` (docs, GREEN)

**Plan metadata:** the docs commit after this file (SUMMARY, STATE.md, ROADMAP.md, state.json).

## Decisions Made

- No sentence in any document says a release exists, that `release.yml` has run, or that `check_installer.py` has run on GitHub: the first run is plan 21-14's dry run. The release checklist sends the owner to the dry run before the hand test.
- The checklist and CLAUDE.md repeat the D-05 and D-03/D-04 rules as plain statements that tests pin (the Git line has no dialog; the New version notice never downloads).
- PKG-02, PKG-05 and PKG-06 stay Pending: they are proved by the dry run and the hand test, not by documentation.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] A count in an existing test moved with the new page**
- **Found during:** Task 2 (running the whole help module)
- **Issue:** `test_help_outline_numbers_follow_the_menu_order` counts the sections of all pages (`27 + catalog + library_folder`); the new page adds six.
- **Fix:** added `len(help_dialog.page_sections("installing"))` to the sum, as the plan asked for ("fix every other pin the new page moves").
- **Files modified:** tests/test_help_dialog.py
- **Verification:** the Task 2 command passes (139 and 119 passed)
- **Committed in:** `af45e2f`

**2. [Rule 3 - Blocking] Test tokens needed lowercase or slash forms**
- **Found during:** Task 1 (first GREEN run)
- **Issue:** the new tests check `scripts/build_installer.py` (the README had the backslash form only), and the lowercase words `import` and `uninstall` (the checklist had only capitalised forms).
- **Fix:** the README names `scripts/build_installer.py` in the prose; two checklist steps were reworded ("Do one import", "Do the uninstall").
- **Files modified:** README.md, packaging/RELEASE-CHECKLIST.md
- **Committed in:** `ac35760`

**Total deviations:** 2 auto-fixed (1 bug, 1 blocking). **Impact:** none on the plan's result.

## Issues Encountered

None. The quick gate is green: **6773 passed, 4 skipped** in 104 s (the four skips are the symlink-privilege and real-KiCad-config skips that were already there; the budget is 10). The pre-publish scan was clean before every commit.

## Wording the owner should read at the release checkpoint (plan 21-15)

- README `### With the installer (Windows)`, the Windows warnings paragraph (SmartScreen and Smart App Control, and the order: check the hash first), and the same text in the User Guide pages Installing and Updating (Windows warnings) and in `packaging/release-notes.md`.
- `packaging/RELEASE-CHECKLIST.md` as a whole, in particular steps 2 (the SmartScreen warning), 7 (the blank-window finding) and 9 (the refusal while the app runs).
- The Smart App Control advice: turn it off for this app or use the source route; it is a machine-wide setting, and the checklist tells you to set it back after the test.

## What this plan could not verify (by design)

- No installer, uninstaller or compiled exe was started; nothing was pushed, tagged, run on GitHub or released. Every statement about the installer's behaviour (the pages, Retry or Cancel, the question with No as the default, the desktop shortcut kept on upgrade) comes from `packaging/installer.nsi` and the 21-12 model of it, not from a run.
- The Windows 11 menu path for Smart App Control (Windows Security > App & browser control) is the documented one; its wording was not checked on a machine.

## Known Stubs

None.

## Threat Flags

None. The published documents hold no workstation path or address (`test_docs_hold_no_workstation_path` now also covers the checklist and the release notes, and the scan was clean). T-21-40: the SHA-256 check comes before the SmartScreen and Smart App Control steps in the README, the User Guide and the notes (a test pins the order in the README and the guide).

## User Setup Required

None.

## Next Phase Readiness

- Ready for 21-14: the dry run of `release.yml` is the first real run of the workflow and of `check_installer.py`; the checklist's preparation steps name it.
- Ready for 21-15: the owner reads the wording listed above and runs the hand test.

## Self-Check: PASSED

- Files exist: `packaging/RELEASE-CHECKLIST.md`, `README.md`, `CLAUDE.md`, `tests/README.md`, `tests/test_docs_split.py`, `tests/test_help_dialog.py`, `kicad_lib_manager/widgets/help_dialog.py`, `.planning/REQUIREMENTS.md`, `.planning/ROADMAP.md` are on disk and tracked.
- Commits `f3e4363`, `ac35760`, `5cb3b03`, `af45e2f`, `cf151c3`, `bb67751` are ancestors of HEAD; the SUMMARY's `commits: 6` comes from `git rev-list --count` against the recorded `plan_head_before`.
- Acceptance greps: 2 installer or source headings in the README, Smart App Control and Visual Studio Build Tools 2022 present, the checklist phrase present, 3 and 3 new test functions, `HELP_PAGES["installing"]` 1, the TOC entry 1, `Standalone executable` 0, `"installing": "2.1"` 1, `## Building and Releasing` 1, `Download Version` 2 in CLAUDE.md, `Nuitka standalone` 1 in REQUIREMENTS.md, `PyInstaller onedir` 0 in ROADMAP.md; CRLF files (README.md, CLAUDE.md, tests/README.md, the two test files, help_dialog.py) have equal CR and line counts, the checklist, REQUIREMENTS.md and ROADMAP.md are LF.
- The three tasks' automated commands pass and the quick gate is green (6773 passed, 4 skipped).

---
*Phase: 21-windows-installer-and-release*
*Completed: 2026-12-06*
