---
phase: 21-windows-installer-and-release
plan: 06
subsystem: packaging
tags: [build, pyinstaller, nsis, pins, spec, sha256, fake-runner]

requires:
  - phase: 21-windows-installer-and-release
    provides: "21-01 _version.py and notices.NOTICE_FILES; 21-02/21-03 --selftest options and the _build_info contract (SCAN_CODE_HASH, MODULES); 21-05 release check"
provides:
  - "scripts/build_installer.py: the one local build command (stdlib only, main(argv, *, root, runner, environ, code_hash, python) -> int, exit 0 / 1 / 2)"
  - "requirements-build.txt: nine exact pins of the build environment"
  - "packaging/kicad_lib_manager.spec: committed PyInstaller onedir spec"
  - ".gitignore group for build/, dist/, build-env/ and the generated _build_info.py"
affects: [21-07, 21-08, 21-09, 21-11]

plan_head_before: 41fb75a57ddb9e70acfa3f3f6c80b20c80d252a3
plan_head_after: 77f26ffdf5f26a0e7706f10f5f32033b641da821

actuals:
  tokens: 12100
  tasks: 2
  commits: 2

tech-stack:
  added: []
  patterns:
    - "a stdlib-only script under scripts/ with a runner seam: every external command goes through one injected callable, so tests use a fake and no real venv, pip, git, PyInstaller or makensis runs"
    - "every refusal is BuildError(message, code): one stderr line, exit 1 (a step failed) or 2 (a prerequisite is wrong), and the installer and checksum are removed again"

key-files:
  created:
    - scripts/build_installer.py
    - tests/test_build_installer.py
    - tests/test_packaging_files.py
    - requirements-build.txt
    - packaging/kicad_lib_manager.spec
  modified:
    - .gitignore

key-decisions:
  - "The build also checks the frozen app: after PyInstaller every name of NOTICE_FILES must exist, non-empty, in a folder named notices anywhere under dist/KiCadLibraryManager (exit 1), so a spec that loses LICENSE fails the build, not the user"
  - "The build env stamp (build-env/requirements-build.sha256) is the sha256 of requirements-build.txt; when it matches, neither pip install nor pip check runs again, but pip list is always compared with the pins"
  - "A runner that cannot start a program (OSError) is a BuildError of code 1, a timeout gives exit code 124 from the default runner"

requirements-completed: []

coverage:
  - id: D1
    description: "One command runs the steps in order with fakes: venv, pip install --no-deps, pip check, pip list, git, PyInstaller, selftest twice (second with --selftest-expect-reuse), makensis, SHA-256 file; _build_info.py exists during the freeze and is gone afterwards"
    requirement: PKG-01
    verification:
      - kind: unit
        ref: "tests/test_build_installer.py#test_build_runs_every_step_in_order"
        status: pass
      - kind: unit
        ref: "tests/test_build_installer.py#test_sha256_file_matches_the_installer"
        status: pass
    human_judgment: false
  - id: D2
    description: "Every wrong prerequisite stops the build with one line and a non-zero code and leaves no installer or checksum (no makensis, version mismatch, unpinned or differing pin, build-env differing from the pins, missing or empty notice)"
    requirement: PKG-01
    verification:
      - kind: unit
        ref: "tests/test_build_installer.py#test_missing_makensis_refuses"
        status: pass
      - kind: unit
        ref: "tests/test_build_installer.py#test_installed_version_differs_from_the_pin"
        status: pass
      - kind: unit
        ref: "tests/test_build_installer.py#test_missing_notice_refuses"
        status: pass
    human_judgment: false
  - id: D3
    description: "A failed freeze, selftest or makensis, an empty scan hash or a frozen app without a notice file fails the build (exit 1) and removes the installer and the checksum, also stale ones of an earlier run"
    requirement: PKG-01
    verification:
      - kind: unit
        ref: "tests/test_build_installer.py#test_makensis_failure_leaves_no_installer"
        status: pass
      - kind: unit
        ref: "tests/test_build_installer.py#test_stale_outputs_are_removed_before_a_build"
        status: pass
      - kind: unit
        ref: "tests/test_build_installer.py#test_selftest_failure_names_the_check"
        status: pass
    human_judgment: false
  - id: D4
    description: "The pins are exact, PySide6-Essentials and shiboken6 equal the dev pin, the spec is onedir, windowed, no UPX, trimmed, ships the notices and LICENSE and bundles no Git, and the build output is git-ignored"
    requirement: PKG-01
    verification:
      - kind: unit
        ref: "tests/test_packaging_files.py"
        status: pass
    human_judgment: false
  - id: D5
    description: "The spec and the pins build a working frozen app with a real PyInstaller 6.22.3"
    requirement: PKG-01
    verification: []
    human_judgment: true
    rationale: "Nothing is installed or built in this plan; the first real build is plan 21-08 after the owner confirms the package list"

duration: 22 min
completed: 2026-12-05
status: complete
---

# Phase 21 Plan 06: The one build command, the spec and the pins Summary

**`scripts/build_installer.py` builds the frozen app and the NSIS installer in one command (pinned build-env, build info, PyInstaller from the committed spec, frozen selftest twice, makensis, SHA-256) and refuses every broken prerequisite in one line; the spec and nine exact pins are committed; nothing was installed or built**

## Performance

- **Duration:** 22 min
- **Started:** 2026-12-05T18:43:00Z
- **Completed:** 2026-12-05T19:06:00Z
- **Tasks:** 2
- **Files modified:** 6 (5 created, 1 modified)

## Accomplishments

- Steps as coded (`_build`): (1) the checks run before any command: `_version.py` read with `ast` against the pyproject version, `requirements-build.txt` read as exact pins, PySide6-Essentials and shiboken6 against `requirements.txt`'s `PySide6==`, LICENSE and the four tracked notice files non-empty, makensis found (MAKENSIS, PATH, `ProgramFiles(x86)` and `ProgramFiles` + `NSIS\makensis.exe`; not with `--no-installer`); (2) `--clean` removes `build/` and `dist/`; (3) the installer and `.sha256` of this version are removed; (4) `ensure_build_env`; (5) `build/version_info.txt` and the generated `_build_info.py` (VERSION, SCAN_CODE_HASH, BUILD_STAMP, COMMIT from `git rev-parse --short HEAD` or `unknown`, MODULES of every package module except `_build_info`), deleted again in a `finally`; (6) PyInstaller with `--noconfirm --clean --distpath dist --workpath build/pyinstaller packaging/kicad_lib_manager.spec` and `PYTHONDONTWRITEBYTECODE=1`; (7) the frozen `--selftest` twice on `build/selftest` (reports `build/selftest-1.txt`, `-2.txt`; the second run has `--selftest-expect-reuse`), the work folder removed afterwards; (8) makensis with `/V2 /DAPPVERSION /DDISTDIR /DOUTDIR packaging/installer.nsi`, cwd `packaging/`; (9) `<installer>.sha256` as `<64 hex>  <name>` plus LF, and the installer path, its size in MB and the checksum path are printed.
- Build environment: `build-env/` made with `python -m venv` when its python is missing; `pip install --disable-pip-version-check --no-deps -r requirements-build.txt` then `pip check` only when the stamp `build-env/requirements-build.sha256` differs from the sha256 of the pins file; `pip list --format=json` is always compared with the pins, and a missing or different package is refused (exit 2) with `delete the build-env folder, then build again`. Names are normalised (`PySide6_Essentials` equals `pyside6-essentials`).
- Refusals as coded: exit 2 for a version mismatch (both versions named), a pin line that is not `name==version`, a build pin that differs from the dev pin, a build-env that differs from the pins, a missing or empty LICENSE or notice file (the file is named) and no makensis; exit 1 for pip failing, PyInstaller failing (last output line quoted), a missing exe, a frozen app without a notice file, a failing or non-passing frozen selftest (the report line is quoted), an empty scan hash, makensis failing and a missing installer. Each prints one `build_installer: <cause>` line; the installer and `.sha256` are removed on every failure.
- Pins (`requirements-build.txt`): PySide6-Essentials==6.12.0, shiboken6==6.12.0, pyinstaller==6.22.3, pyinstaller-hooks-contrib==2026.10, altgraph==0.17.5, pefile==2024.8.26, pywin32-ctypes==0.2.3, packaging==26.4, setuptools==84.2.1; no version was bumped.
- Spec choices (`packaging/kicad_lib_manager.spec`): onedir (`exclude_binaries=True`, `COLLECT`), `console=False`, `upx=False` in EXE and COLLECT, entry `kicad_lib_manager.py`, hidden import `kicad_lib_manager._build_info`, the resources folder and LICENSE (into `resources/notices`) as data, version resource `build/version_info.txt`, icon `app_icon.ico`, `excludes=["tkinter"]`, and the Q1 trim (binaries ending in `opengl32sw.dll`, datas with a `translations` path segment; the revert is deleting two lines). Nothing bundles Git.
- `.gitignore` (CRLF kept) has a new group `# Windows build output (scripts/build_installer.py)` with `build/`, `dist/`, `build-env/` and `kicad_lib_manager/_build_info.py`; nothing tracked is under those names.
- Tests added: `tests/test_build_installer.py` (33 functions, 47 cases with the parametrised notice test) and `tests/test_packaging_files.py` (11). A fake runner answers every command; no test starts a real venv, pip, git, PyInstaller or makensis, and `env/` holds no PyInstaller.

## Task Commits

1. **Task 1: tracer - the one build command with fake-runner tests** - `e5a8620` (feat)
2. **Task 2: the spec, the exact pins and the ignored build output** - `77f26ff` (feat)

**Plan metadata:** the docs commit that holds this SUMMARY, STATE.md, ROADMAP.md and `.planning/state.json` (plain `git commit`).

RED was run first both times: `tests/test_build_installer.py` failed at collection (no script) and all 11 tests of `tests/test_packaging_files.py` failed (no files).

## Files Created/Modified

- `scripts/build_installer.py` - the build command (LF)
- `tests/test_build_installer.py` - fake-runner tests of every step and refusal (LF)
- `tests/test_packaging_files.py` - text checks of pins, spec and ignore rules (LF)
- `requirements-build.txt` - nine pins (LF)
- `packaging/kicad_lib_manager.spec` - the PyInstaller spec (LF)
- `.gitignore` - the build output group (CRLF kept, edited with the Edit tool)

## Decisions Made

- The build checks the frozen result as well as the sources (`check_frozen_notices`), because the spec is what copies LICENSE into the frozen notices folder (21-01's hand-off); the lookup is any `notices` folder under `dist/KiCadLibraryManager`, so it does not depend on PyInstaller's `_internal` name.
- When the stamp matches, `pip check` is skipped as well as `pip install`; the always-run `pip list` comparison is what protects a reused environment.
- `find_makensis` resolves `shutil.which` at call time so a test can replace it.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical functionality] Post-freeze notice check**
- **Found during:** Task 1
- **Issue:** The plan checks the notice files in the source tree only, but the orchestrator's note and 21-01's hand-off require the frozen notices folder to hold every name of `NOTICE_FILES`; a spec that stopped copying LICENSE would pass the build.
- **Fix:** `check_frozen_notices(app_dir)` after PyInstaller (exit 1, file named); the fake runner in the tests writes the notices, and `test_frozen_build_without_a_notice_fails` covers the refusal.
- **Files modified:** `scripts/build_installer.py`, `tests/test_build_installer.py`
- **Verification:** `tests/test_build_installer.py`
- **Committed in:** `e5a8620`

---

**Total deviations:** 1 auto-fixed (1 missing critical check)
**Impact on plan:** None on the command's interface; one extra failure case. The real PyInstaller layout of the frozen notices folder is unconfirmed until plan 21-08, so the check looks under any `notices` folder.

## Issues Encountered

None. The quick gate ran green on the first try (no timing test stopped it).

## Known Stubs

None.

## Threat Flags

None. The build runs no network command except what pip does at the 21-08 first install; T-21-SC is handled by installing nothing here.

## User Setup Required

None in this plan. Before plan 21-08 the owner confirms the nine build pins at its checkpoint; the first real build also needs NSIS 3 (makensis) on the build machine.

## Next Phase Readiness

- Plan 21-07's `packaging/installer.nsi` must read `/DAPPVERSION`, `/DDISTDIR` (the onedir folder, absolute) and `/DOUTDIR` (the dist folder), and write `KiCad-Library-Manager-${APPVERSION}-setup.exe` into `OUTDIR`; the script is run with cwd `packaging/`, so relative includes such as `detect.nsh` resolve there.
- Plan 21-08 does the first real build; open points for it: the frozen notices location (the check searches any `notices` folder), whether `pip list` names match the pins in a real build-env, and the Q1 trim on a real GPU.
- Quick gate before the docs commit: 6630 passed, 4 skipped (budget 10), 121 s.

## Self-Check: PASSED

- Created files exist on disk (checked for all five).
- Commits `e5a8620` and `77f26ff` are ancestors of HEAD.
- Acceptance criteria of both tasks were re-run and pass (grep counts 7, 1, 7; 9 pins; 3 spec lines; 4 ignore lines; no PyInstaller in `env/`); the pre-publish scan was clean before each commit.

---
*Phase: 21-windows-installer-and-release*
*Completed: 2026-12-05*
