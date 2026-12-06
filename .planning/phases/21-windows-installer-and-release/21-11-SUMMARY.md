---
phase: 21-windows-installer-and-release
plan: 11
subsystem: packaging
tags: [nuitka, build, installer, hash-pinned, msvc, selftest]

requires:
  - phase: 21-windows-installer-and-release
    provides: "21-09 the Nuitka build script with hashed pins, the MSVC preflight and the checked Dependency Walker download; 21-10 the uninstall list and the installer for the flat folder"
provides:
  - "The first real Nuitka build on the owner's machine: dist/KiCadLibraryManager (87 MB, 66 files), dist/KiCad-Library-Manager-3.0.0-setup.exe (23.1 MB) and its .sha256, all git-ignored"
  - "The compiled app passed its selftest twice (11 checks each, the second run reusing the first run's saved scan in a new process)"
  - "The record of the toolchain versions, times and sizes that plans 21-12 to 21-14 build on"
affects: [21-12, 21-13, 21-14]

plan_head_before: 8d1f101ce75af41be28087922bb64435558b3eab
plan_head_after: 8d1f101ce75af41be28087922bb64435558b3eab

actuals:
  tokens: 12000
  tasks: 3
  commits: 0

tech-stack:
  added: []
  patterns:
    - "the build environment is separate from the project's env/: build-env/ holds exactly four hash-pinned packages (plus pip) and was never read by the app or the tests"

key-files:
  created: []
  modified: []

key-decisions:
  - "No fix to the build tooling was needed: the first real build passed with the files of plans 21-09 and 21-10 unchanged"

requirements-completed: [PKG-01, PKG-04]

coverage:
  - id: D1
    description: "Every prerequisite of the build holds on the real repository and machine before anything is installed (version, four pins, notices, options file, makensis, MSVC)"
    requirement: PKG-01
    verification:
      - kind: other
        ref: "Task 1 automated command: printed `3.0.0 4 17 makensis found MSVC found`, exit 0"
        status: pass
    human_judgment: false
  - id: D2
    description: "The one build command exits 0 and leaves the app folder, the uninstall list, the installer and its SHA-256 file; both compiled selftest reports read `selftest passed: 11 checks`"
    requirement: PKG-01
    verification:
      - kind: other
        ref: "env/Scripts/python.exe scripts/build_installer.py: exit 0 after 8 min 27 s; build/selftest-1.txt and build/selftest-2.txt both `selftest passed: 11 checks`"
        status: pass
    human_judgment: false
  - id: D3
    description: "PKG-04 on a real compiled app: the compiled selftest (scan signature, saved scan reused in a second process, PATH folder check, scratch folders only) passed twice"
    requirement: PKG-04
    verification:
      - kind: other
        ref: "build/selftest-1.txt and build/selftest-2.txt: `selftest passed: 11 checks`"
        status: pass
    human_judgment: false
  - id: D4
    description: "The build changed nothing tracked and installed nothing into env/; the installer and the compiled exe were never started outside the build script's own selftest"
    requirement: PKG-01
    verification:
      - kind: other
        ref: "git status --short clean; env/Lib/site-packages holds no nuitka; reg query HKCU\\Software\\KiCadLibraryManager finds no key; kicad_lib_manager/_build_info.py and nuitka-crash-report.xml absent"
        status: pass
    human_judgment: false
  - id: D5
    description: "That the installed app works on a clean Windows account (install, first start, upgrade, uninstall)"
    verification: []
    human_judgment: true
    rationale: "The installer must never run on this account; the CI installer check (plan 21-12) and the owner's D-05 hand test (plan 21-14) prove it"

duration: 20min
completed: 2026-12-06
status: complete
---

# Phase 21 Plan 11: The first real Nuitka build Summary

**The owner approved the four hash-pinned build packages and the Dependency Walker download; one `build_installer.py` run then compiled the app with Nuitka 4.4.1 (cl 14.3), passed the compiled selftest twice and produced a 23.1 MB installer with its SHA-256, without a single fix to the build tooling.**

## Performance

- **Duration of the real build:** 8 min 27 s wall time (start 09:54:45, end 10:03:12), exit code 0, from a cold `build-env/` (first install of the four packages, the source-archive build of Nuitka, the Dependency Walker download, the compile, two selftests, makensis). The Nuitka step's own time was not measured separately.
- **Tasks:** 3 (Task 1 tracer, Task 2 blocking checkpoint, Task 3 auto build)
- **Files modified:** 0 tracked files (the plan changes nothing in the repository; build output is git-ignored)

## Accomplishments

- Task 1 (tracer): the prerequisite check of the real repository printed `3.0.0 4 17 makensis found MSVC found`: the version equals pyproject, 4 hash pins, 17 option lines in `packaging/nuitka-options.txt`, makensis found in `<NSIS>`, the C++ x86/x64 build tools found in `<VS>`. Nothing was installed or downloaded by it.
- Task 2 (blocking checkpoint, never auto-approved): see the owner's answer below.
- Task 3: the real build, recorded below.

## Task 2: the owner's answer

At the blocking checkpoint the owner was shown the four lines of `requirements-build.txt` with their SHA-256 hashes (PySide6-Essentials 6.12.0, shiboken6 6.12.0, Nuitka 4.4.1 as a source archive whose setuptools build backend runs at install time, setuptools 84.2.1) and the one non-PyPI download (Dependency Walker 2.2 x64 from dependencywalker.com, 468,618 bytes, pinned SHA-256). The owner answered **"approved"** directly in the main session (typed to the orchestrator, not to this executor). On that approval the orchestrator ran the Task 3 build itself; this executor did not start the build and only recorded its results.

## The build record (Task 3)

| Item | Value |
|------|-------|
| Command | `env/Scripts/python.exe scripts/build_installer.py` (stdin from the null device), run from `<repo>` |
| Start / end / wall time | 09:54:45 / 10:03:12 / 8 min 27 s |
| Exit code | 0 |
| Script output | `Installer: dist\KiCad-Library-Manager-3.0.0-setup.exe (23.1 MB)`, and the `.sha256` file beside it |
| Installer size | 24,232,587 bytes (23.1 MB) |
| SHA-256 line | `9245f26fc60b746225102fb75802780fcb6ffc803af8c7181c762fb6e4b71a3e  KiCad-Library-Manager-3.0.0-setup.exe` |
| App folder `dist/KiCadLibraryManager` | 87 MB on disk, 66 files, 34 top-level entries: `KiCadLibraryManager.exe`, `python314.dll`, `python3.dll`, `qt6core/gui/widgets/network/svg` dlls, `pyside6.abi3.dll`, `shiboken6.abi3.dll`, the `PySide6/`, `shiboken6/` and `kicad_lib_manager/` folders, the Microsoft C++ runtime dlls (`msvcp140*`, `vcruntime140*` from MSVC 14.38.33135, vc143), OpenSSL (`libcrypto-3`, `libssl-3`, `libffi-8`) and the `.pyd` modules; no bundle subfolder |
| Selftest 1 (`build/selftest-1.txt`) | `selftest passed: 11 checks` |
| Selftest 2 (`build/selftest-2.txt`) | `selftest passed: 11 checks` (reuses the first run's saved scan, which the script requires) |
| Uninstall list `build/uninstall-files.nsh` | 78 lines (one comment line, one `Delete` per file, one non-recursive `RMDir` per folder) |
| Nuitka report | `build/nuitka-report.xml` names the MSVC compiler; `nuitka --version` reports `Version C compiler: cl (cl 14.3).` |
| Dependency Walker zip | `build/nuitka-cache/downloads/depends/x86_64/depends22_x64.zip`, 468,618 bytes, SHA-256 `35db68a613874a2e8c1422eb0ea7861f825fc71717d46dabf1f249ce9634b4f1` (equals the pin) |

### Versions

| Tool | Version |
|------|---------|
| Python (project `env/` and `build-env/`) | 3.14.4, standard python.org CPython (MSC v.1944 64 bit) |
| Nuitka | 4.4.1 |
| PySide6_Essentials | 6.12.0 |
| shiboken6 | 6.12.0 |
| setuptools | 84.2.1 |
| pip (in build-env) | 26.0.1 |
| C compiler | MSVC `cl 14.3` (Visual Studio Build Tools 2022, found in `<VS>`) |
| NSIS | 3.12 (`<NSIS>`) |

`build-env/` holds exactly Nuitka 4.4.1, PySide6_Essentials 6.12.0, setuptools 84.2.1 and shiboken6 6.12.0 (plus pip).

### Leftover and safety checks (all read-only)

- `git status --short` is clean (`build/`, `dist/`, `build-env/` are git-ignored).
- `env/Lib/site-packages` holds no Nuitka: nothing was installed into the project's `env/`.
- `reg query "HKCU\Software\KiCadLibraryManager"` finds no key: the installer was never run on this account.
- `kicad_lib_manager/_build_info.py` and `nuitka-crash-report.xml` do not exist.

## Task Commits

None: the plan changes no tracked file. The only commit is the docs commit that holds this SUMMARY, STATE.md, ROADMAP.md, REQUIREMENTS.md and state.json.

## Decisions Made

None beyond the plan. The build tooling of plans 21-09 and 21-10 needed no fix.

## Deviations from Plan

None - plan executed exactly as written. One procedural note: the Task 3 build was run by the orchestrator on the owner's "approved" answer instead of by this executor; the build command, the checks and the results are the plan's.

## Issues Encountered

Quick gate after the build (`pytest -x -q`): 6708 passed, 4 skipped (symlink privilege and real-KiCad-config skips), 43 corpus tests deselected, 132 s, green on the first run; no timing test failed. The pre-publish scan of the five changed files was clean.

None otherwise. The Nuitka step's own duration was not recorded by the build script's output, so only the total wall time is given; the research's estimate of 7 to 10 minutes for a cold build held (8 min 27 s).

## Known Stubs

None.

## Threat Flags

None. The threats of the plan are covered: T-21-SC by the owner's blocking approval before the first install and the hash-checked two-pass install; T-21-60 by the pinned source archive hash; T-21-51 by the re-hashed Dependency Walker zip; T-21-32 by the unset registry key (the installer was never run); T-21-33 by placeholder paths in this file and a clean `git status`.

## User Setup Required

None.

## Next Phase Readiness

- 21-12 (`release.yml` and the CI-only `scripts/check_installer.py`) can rely on the proven command and on the numbers above (about 8.5 minutes cold on this machine; the plan's 45-minute CI limit has a wide margin).
- Assumption A16 (the silent in-place upgrade) and the installed app's behaviour on a clean account remain unproven here by design: the CI installer check and the owner's D-05 hand test cover them.
- The local `dist/` installer is not a release artifact; the release workflow builds its own.

## Self-Check: PASSED

- Files exist: `dist/KiCad-Library-Manager-3.0.0-setup.exe`, its `.sha256`, `dist/KiCadLibraryManager/KiCadLibraryManager.exe`, `build/selftest-1.txt`, `build/selftest-2.txt`, `build/uninstall-files.nsh`.
- The setup file's SHA-256 line matches the `.sha256` file.
- No task commits exist for this plan (none were needed).
