---
phase: 21-windows-installer-and-release
plan: 09
subsystem: packaging
tags: [nuitka, build, pins, hashes, msvc, dependency-walker, fake-runner]

requires:
  - phase: 21-windows-installer-and-release
    provides: "21-06 scripts/build_installer.py with its runner seam; 21-08 the compiled detection, the notices and folder selftest checks and the _build_info contract"
provides:
  - "packaging/nuitka-options.txt: the committed Nuitka standalone options (never onefile), read by the build script"
  - "requirements-build.txt: four hash-pinned packages (PySide6-Essentials, shiboken6, Nuitka 4.4.1, setuptools 84.2.1)"
  - "scripts/build_installer.py for Nuitka: options file, two-pass hashed install, MSVC 14.3 preflight, hash-checked Dependency Walker download, stdin closed, crash-report cleanup, move of the .dist folder to dist/KiCadLibraryManager"
  - ".gitignore lines nuitka-crash-report.xml, *.build/, *.dist/"
affects: [21-10, 21-11, 21-12]

plan_head_before: de63c063c9ba3a7b4b672589d683cccb155d2c65
plan_head_after: f4098d2d1016f0a1431bd31e513635b2cf0d9746

actuals:
  tokens: 18500
  tasks: 3
  commits: 3

tech-stack:
  added: []
  patterns:
    - "every external command and the one download go through an injected callable (runner, fetch), so tests use fakes and an autouse fixture makes any real fetch fail the test"
    - "the build refuses with BuildError(message, code): exit 2 for a wrong prerequisite, exit 1 for a failed step, one stderr line, and the installer and checksum are removed again"

key-files:
  created:
    - packaging/nuitka-options.txt
  modified:
    - scripts/build_installer.py
    - requirements-build.txt
    - tests/test_build_installer.py
    - tests/test_packaging_files.py
    - .gitignore
  deleted:
    - packaging/kicad_lib_manager.spec

key-decisions:
  - "The options file is exactly the addendum's Q3 block with --msvc=14.3 (resolution Q1) and no Qt plugin option (resolution Q2); the script appends --file-version, --product-version and the entry file"
  - "read_nuitka_options also refuses any other --mode= line than --mode=standalone, so no accelerated or app mode can slip in beside it"
  - "The setuptools pin is checked with the other prerequisites (before any command), not only when the install runs"
  - "A stale build/nuitka/KiCadLibraryManager.dist is removed before Nuitka runs, so an old exe can never be taken for the output of a failed run"
  - "Only the win_amd64 wheels of PySide6-Essentials and shiboken6 are hash-pinned (PyPI also has win_arm64, macOS and Linux wheels; this build and the CI runner are amd64)"

requirements-completed: [PKG-07]

coverage:
  - id: D1
    description: "One command runs venv, the two hashed pip passes, pip check, pip list, the MSVC preflight, the Dependency Walker step, git, Nuitka from the options file, the compiled selftest twice, makensis and the SHA-256 file, in that order, with stdin closed and NUITKA_CACHE_DIR under build/"
    requirement: PKG-01
    verification:
      - kind: unit
        ref: "tests/test_build_installer.py#test_build_runs_every_step_in_order"
        status: pass
      - kind: unit
        ref: "tests/test_build_installer.py#test_default_runner_closes_stdin"
        status: pass
      - kind: unit
        ref: "tests/test_build_installer.py#test_nuitka_folder_is_moved_to_dist"
        status: pass
    human_judgment: false
  - id: D2
    description: "Every wrong prerequisite or failed step stops the build with one line and a non-zero code and leaves no installer, checksum or crash report: bad options file, onefile or download-consent option, pins without a SHA-256, a build-env that differs from the pins, MSVC other than 14.3, a Dependency Walker with another hash or a failed download, Nuitka failing or writing no exe"
    requirement: PKG-01
    verification:
      - kind: unit
        ref: "tests/test_build_installer.py#test_bad_options_file_refuses"
        status: pass
      - kind: unit
        ref: "tests/test_build_installer.py#test_pins_need_a_hash"
        status: pass
      - kind: unit
        ref: "tests/test_build_installer.py#test_missing_msvc_refuses"
        status: pass
      - kind: unit
        ref: "tests/test_build_installer.py#test_dependency_walker_with_another_hash_refuses"
        status: pass
      - kind: unit
        ref: "tests/test_build_installer.py#test_nuitka_failure_removes_the_crash_report"
        status: pass
    human_judgment: false
  - id: D3
    description: "PKG-07 build half: the build refuses before anything runs when LICENSE or a tracked notice file is missing or empty, and after Nuitka when the compiled app folder lacks one of the five in a notices folder (the line names packaging/nuitka-options.txt)"
    requirement: PKG-07
    verification:
      - kind: unit
        ref: "tests/test_build_installer.py#test_missing_notice_refuses"
        status: pass
      - kind: unit
        ref: "tests/test_build_installer.py#test_frozen_build_without_a_notice_fails"
        status: pass
    human_judgment: false
  - id: D4
    description: "The pins are four exact hashed lines (Nuitka is the measured archive, setuptools 84.2.1), the options build a standalone windowed folder with the PySide6 plugin and no Git, the spec is gone and the Nuitka leftovers are ignored"
    requirement: PKG-01
    verification:
      - kind: unit
        ref: "tests/test_packaging_files.py#test_build_pins_are_exact_and_hashed"
        status: pass
      - kind: unit
        ref: "tests/test_packaging_files.py#test_options_build_a_standalone_folder"
        status: pass
      - kind: unit
        ref: "tests/test_packaging_files.py#test_build_output_is_ignored"
        status: pass
    human_judgment: false
  - id: D5
    description: "The options, the pins and the download build a working compiled app with a real Nuitka 4.4.1 and MSVC 14.3"
    requirement: PKG-01
    verification: []
    human_judgment: true
    rationale: "Nothing is installed, downloaded or built in this plan; the first real build is plan 21-11 after the owner confirms the four packages and the one download"

duration: 25 min
completed: 2026-12-05
status: complete
---

# Phase 21 Plan 09: The Nuitka build command, hashed pins and Dependency Walker Summary

**`scripts/build_installer.py` now compiles with Nuitka standalone from `packaging/nuitka-options.txt`, installs four hash-pinned packages in two `--require-hashes` passes, refuses unless Nuitka reports MSVC 14.3, checks the one Dependency Walker download against its pinned SHA-256, closes stdin for every command and moves the `.dist` folder to `dist/KiCadLibraryManager`; nothing was installed, downloaded or built**

## Performance

- **Duration:** about 25 min
- **Completed:** 2026-12-05
- **Tasks:** 3
- **Files modified:** 7 (1 created, 5 modified, 1 deleted)

## Accomplishments

- Options file (`packaging/nuitka-options.txt`, LF): two comment lines and the 17 option lines of the research addendum's Q3 block in that order: `--mode=standalone`, `--enable-plugin=pyside6`, `--windows-console-mode=disable`, the icon, `--include-package=kicad_lib_manager`, `--include-data-dir=kicad_lib_manager/resources=kicad_lib_manager/resources`, `--include-data-files=LICENSE=kicad_lib_manager/resources/notices/LICENSE`, `--output-dir=build/nuitka`, `--output-folder-name=KiCadLibraryManager`, `--output-filename=KiCadLibraryManager.exe`, `--msvc=14.3`, company, product, description, copyright, `--update-check=never` and `--report=build/nuitka-report.xml`. No Qt plugin option (the default set), no download-consent option, nothing of Git. `packaging/kicad_lib_manager.spec` is removed with `git rm`.
- Hand-offs of 21-08 done: the generated `_build_info.py` (VERSION, SCAN_CODE_HASH, BUILD_STAMP, COMMIT, MODULES) is written before Nuitka runs and deleted afterwards in a `finally`; `LICENSE` is copied into `kicad_lib_manager/resources/notices/` of the compiled app by the `--include-data-files` option (and the other four notice files come with the resources folder), which `check_frozen_notices` verifies; the fake selftest reports now say `selftest passed: 11 checks`.
- Script (`scripts/build_installer.py`, LF): new constants (`NUITKA_OPTIONS`, `NUITKA_OUTPUT`, `NUITKA_CACHE`, `CRASH_REPORT`, `ENTRY`, `REQUIRED_OPTIONS`, `HASHED_PIN_RE`, `DEPENDS_URL`, `DEPENDS_SHA256`, `DEPENDS_MAX_BYTES`, `DEPENDS_PARTS`, `DEPENDS_ZIP`) and functions `read_nuitka_options`, `nuitka_command`, `pin_line`, `check_c_compiler`, `_HttpsOnlyRedirects`, `default_fetch`, `ensure_dependency_walker`; `main(..., fetch=None)`. `version_info_text` and every PyInstaller word are gone.
- Order of `_build`: checks (version, hashed pins, dev pin, setuptools pin, notices, options file, makensis) before any command; `--clean`; stale outputs removed; `ensure_build_env` (venv, pass 1 setuptools from `build-env/setuptools-pin.txt`, pass 2 `-r requirements-build.txt --no-build-isolation --no-cache-dir`, both `--no-deps --require-hashes`; `pip check`; stamp; always `pip list` against the pins); `nuitka --version` (exit 1 `Nuitka could not start`, exit 2 unless `Version C compiler: cl (cl 14.3).`, the version taken from the options file's `--msvc=` line); Dependency Walker; build info; stale `.dist` removed; Nuitka (cwd the repository root, `PYTHONDONTWRITEBYTECODE=1`, `NUITKA_CACHE_DIR=<repo>/build/nuitka-cache`, options, `--file-version=<v>.0`, `--product-version=<v>.0`, `kicad_lib_manager.py`); a failed run deletes `nuitka-crash-report.xml` and gives exit 1 `Nuitka failed (exit n): <last line>`; the exe is checked, `dist/KiCadLibraryManager` replaced by the moved `.dist` folder, notices checked; compiled selftest twice; makensis; SHA-256. `default_runner` passes `stdin=subprocess.DEVNULL` to every command.
- Dependency Walker (`ensure_dependency_walker`): folder `build/nuitka-cache/downloads/depends/x86_64/`; a cached zip is re-hashed every build and, when it differs, the folder is emptied and the zip fetched again; the fetch is HTTPS only (`_HttpsOnlyRedirects` raises on a redirect to `http://`, `default_fetch` raises `ValueError` for a non-https address before opening anything and reads at most 2 MiB); a download that fails or whose SHA-256 differs is exit 2 and nothing is written; unpacked files beside the zip that differ from the zip's member of the same name are deleted. Nothing of it is tracked (`git ls-files` shows no `depends` file).
- `.gitignore` (CRLF kept, counted through Python: 49 CRs for 49 lines, Edit tool): `nuitka-crash-report.xml`, `*.build/`, `*.dist/` added to the build-output group.

## The pins (plan 21-11 shows these to the owner)

Read once from PyPI's JSON metadata (`https://pypi.org/pypi/<name>/<version>/json`, `digests.sha256`); nothing was downloaded or installed. Nuitka's archive hash equals the one the research measured, so nothing stopped.

| Package | File | sha256 |
|---|---|---|
| PySide6-Essentials 6.12.0 | `pyside6_essentials-6.12.0-cp310-abi3-win_amd64.whl` | `c9a95102aa23c1f86516a30d5a9be37552d324eee7e567eb7508973f1218cb42` |
| shiboken6 6.12.0 | `shiboken6-6.12.0-cp310-abi3-win_amd64.whl` | `a1906cb8116869178c64b6bab52623bbc8b4ceed7b30bfc3c9aa0f6e67f6438e` |
| Nuitka 4.4.1 | `nuitka-4.4.1.tar.gz` (source archive) | `217fe3dcf4c9a7a946286c48a3e539517674298af8d42975b47576b3adedbf17` |
| setuptools 84.2.1 | `setuptools-84.2.1-py3-none-any.whl` | `ca140b45d5325a9478f880e351484f62fef15f336462e449ca0c03c873d589c2` |

PyPI lists one `win_amd64` wheel per Qt package (the other files of those releases are win_arm64, macOS and Linux and are not pinned). The one non-PyPI download is `https://dependencywalker.com/depends22_x64.zip` with sha256 `35db68a613874a2e8c1422eb0ea7861f825fc71717d46dabf1f249ce9634b4f1` (468,618 bytes when the research measured it); it is not fetched in this plan.

## Task Commits

1. **Task 1 (tracer): Nuitka from the options file, folder moved to dist, spec removed** - `8ffa1cc` (feat)
2. **Task 2: four hash-pinned packages, two-pass install, MSVC 14.3 preflight** - `3f24b7a` (feat)
3. **Task 3: hash-checked Dependency Walker download, ignore lines** - `f4098d2` (feat)

**Plan metadata:** the docs commit with this SUMMARY, STATE.md, ROADMAP.md, REQUIREMENTS.md and `.planning/state.json` (plain `git commit`).

TDD: tests came first each time. RED evidence: Task 1, 41 failures (the repo fixture no longer wrote a spec, `read_nuitka_options` and the nuitka kind did not exist, the spec still tracked); Task 2, 55 failures (the old pin reader refused the hashed lines, no `check_c_compiler`, no preflight); Task 3, a collection error (`build.DEPENDS_SHA256` did not exist) and the ignore-rule test failing. Each RED failed on the planned assertion.

## Tests added, changed or removed

- `tests/test_build_installer.py` (LF): `PINS` is four hashed lines; `FakeRunner` has the kinds `nuitka` and `nuitka-version`, knobs `nuitka_code`, `skip_exe`, `compiler_line`, `version_code`, and records the pip installs and the setuptools pin file; `FakeFetch`, `fake_zip` and the autouse `_no_real_download` fixture (a real fetch fails the test with `a test reached the network`); `run_build(..., fetch=)`. New or rewritten: `test_build_runs_every_step_in_order`, `test_nuitka_folder_is_moved_to_dist`, `test_nuitka_failure_removes_the_crash_report`, `test_nuitka_without_the_exe_fails`, `test_stale_nuitka_crash_report_is_not_left_after_a_failure`, `test_options_file_is_read_in_order`, `test_the_test_options_are_valid`, `test_bad_options_file_refuses` (12 cases), `test_missing_options_file_refuses`, `test_default_runner_closes_stdin`, `test_default_runner_passes_devnull_as_stdin`, `test_setuptools_is_installed_first_with_its_hash`, `test_pins_need_a_hash` (3 cases), `test_unpinned_build_requirement_refuses`, `test_missing_setuptools_pin_refuses`, `test_installed_version_differs_from_the_pin`, `test_installed_package_missing_is_refused`, `test_missing_msvc_refuses` (3 cases), `test_nuitka_version_failure_is_a_failure`, `test_nuitka_version_runs_with_the_nuitka_environment`, `test_check_c_compiler`, `test_read_pins_rejects_anything_but_exact_hashed_pins`, the eight Dependency Walker tests of the plan plus `test_default_fetch_reads_at_most_the_cap`. Removed: `test_version_info_text_holds_the_version_and_name`, `test_version_info_is_written_before_the_freeze`, `test_pyinstaller_failure`.
- `tests/test_packaging_files.py` (LF): the spec constant, `_spec_code`, the seven spec tests and `test_pyinstaller_is_the_measured_version` are replaced by `_options()` and `test_options_build_a_standalone_folder`, `test_options_are_windowed_with_the_pyside6_plugin`, `test_options_ship_resources_notices_and_licence`, `test_options_name_the_exe_folder_and_compiler`, `test_options_never_list_the_entry_or_the_version`, `test_options_bundle_no_git`, `test_no_spec_file`, `test_build_pins_are_exact_and_hashed`, `test_nuitka_is_the_measured_archive`, `test_setuptools_builds_the_source_archive`; `test_build_output_is_ignored` requires the three new lines.
- No test runs a real venv, pip, git, Nuitka or makensis, and none opens a connection. `env/Lib/site-packages` holds no `nuitka`.

## Decisions Made

- See `key-decisions` above (any other `--mode=` refused; setuptools pin checked early; stale `.dist` removed before Nuitka; win_amd64 wheels only).

## Deviations from Plan

None - plan executed exactly as written. (The two small additions in `key-decisions`, the refusal of any `--mode=` line other than standalone and the removal of a stale `.dist` folder before Nuitka runs, are within the plan's intent of refusing onefile and not mistaking an old exe for new output.)

## Issues Encountered

- A first test file edit lost its `\n` escapes through a scripting layer (a string literal split over two lines); caught at collection and fixed before any commit. No effect on the result.

## Quality gate

`env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider`: 6690 passed, 4 skipped, 43 corpus tests deselected, 122 s. The four skips are the symlink and real-config tests, unchanged. No timing test stopped the run.

## User Setup Required

None in this plan. Before plan 21-11's first real build the owner confirms the four packages above and the one Dependency Walker download, and needs Visual Studio Build Tools 2022 with the "Desktop development with C++" workload (MSVC 14.3) and NSIS 3.12+.

## Next Phase Readiness

- Plan 21-10 can adapt `installer.nsi`, `check_installer.py` and the docs: the script moves the folder to `dist/KiCadLibraryManager` and passes `/DDISTDIR=<repo>/dist/KiCadLibraryManager` unchanged; the uninstall list of the research (Q5) is not generated here.
- Plan 21-11 is the first real build: it installs the pins into `build-env/`, runs the MSVC preflight against the real `nuitka --version` (Assumption A18: only the positive `cl (cl 14.3)` line was ever seen), downloads Dependency Walker once and runs the compiled selftest expecting 11 checks.
- PKG-01 stays pending in REQUIREMENTS.md: a working compiled app is proven only by the real build. PKG-07's build half is covered here (marked complete, as it already was).

## Self-Check: PASSED

- Created and changed files exist: `packaging/nuitka-options.txt`, `scripts/build_installer.py`, `requirements-build.txt`, `tests/test_build_installer.py`, `tests/test_packaging_files.py`, `.gitignore`; `packaging/kicad_lib_manager.spec` is gone from disk and from `git ls-files`.
- Commits `8ffa1cc`, `3f24b7a` and `f4098d2` are ancestors of HEAD; `git rev-list --count de63c06..HEAD` is 3 at SUMMARY time.
- Acceptance greps: no `PyInstaller` or `version_info` in the script, `stdin=subprocess.DEVNULL` 1, `NUITKA_CACHE_DIR` 1, `"-m", "nuitka"` 1, `--require-hashes` 3, `--no-build-isolation` 3, 4 `--hash=sha256:` lines and 4 `==` lines in `requirements-build.txt`, the Nuitka hash once, no `pyinstaller` there, the Dependency Walker hash once in the script, no Dependency Walker file tracked, the three ignore lines present with CRLF intact.
