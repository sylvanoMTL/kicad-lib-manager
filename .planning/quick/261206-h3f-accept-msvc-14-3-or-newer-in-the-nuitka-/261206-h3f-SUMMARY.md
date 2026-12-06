---
phase: quick-261206-h3f
plan: 01
subsystem: build
tags: [nuitka, msvc, build, release]
requires: []
provides:
  - "Nuitka build accepts MSVC 14.3 or newer (--msvc=latest)"
affects: [packaging, release-workflow]
key-files:
  modified:
    - packaging/nuitka-options.txt
    - scripts/build_installer.py
    - tests/test_build_installer.py
    - tests/test_packaging_files.py
    - tests/test_docs_split.py
    - README.md
    - CLAUDE.md
    - .github/workflows/release.yml
decisions:
  - "Options file uses --msvc=latest; the preflight compares the cl version as an integer tuple against MIN_MSVC = (14, 3) and no longer reads the options value"
status: complete
commits: 3
plan_head_before: 93740e0ceafd74d25457187e0bf94a294406bf8c
plan_head_after: 1b5a83f8b52807dd9f12b71f722be5f28538b27b
actuals:
  tokens: 14000
  tasks: 2
  commits: 3
completed: 2026-12-06
---

# Quick 261206-h3f: Accept MSVC 14.3 or newer in the Nuitka build

The Nuitka build now takes the newest installed MSVC (`--msvc=latest`) and its preflight accepts any `cl` of 14.3 or newer, so the release dry run on windows-latest (MSVC 14.5) gets past "Build the installer" while a local build with Build Tools 2022 (14.3) keeps working.

## Nuitka source check (Task 1, step 0, read only in build-env, Nuitka 4.4.1)

The planning-time facts all hold, so the value used is `latest`:

- `nuitka/options/OptionParsing.py` (--msvc): the help lists `latest` as an allowed value beside `14.3` and `list`.
- `nuitka/options/Options.py`: only `latest`, `list` and an `X.Y` number pass Nuitka's own check.
- `nuitka/build/SconsUtils.py`: `latest` becomes `MSVC_VERSION=None`, so SCons takes the newest installed MSVC.
- `nuitka/build/SconsCompilerSettings.py`: the MinGW / Zig download fallback sits under `if compiler_path is None and msvc_version is None`. With `--msvc` set, the `elif compiler_path is None` branch ("A requested MSVC version was not found, and no fallback is attempted") ends in Nuitka's no-compiler error. So no MinGW or Zig download can happen. Nuitka itself also refuses MSVC below 14.3 for Python 3.11+, which matches the floor.

## Commits

| Commit | Message |
| ------ | ------- |
| d3c85f8 | test(build): MSVC 14.3 or newer: failing tests (RED) |
| 56a0a8e | fix(build): accept MSVC 14.3 or newer in the Nuitka build (--msvc=latest) |
| 1b5a83f | docs(build): a local build needs Visual Studio Build Tools 2022 or newer |

## What changed

- `packaging/nuitka-options.txt`: the one msvc line is `--msvc=latest`.
- `scripts/build_installer.py`: `MIN_MSVC = (14, 3)`; `COMPILER_CL_RE` captures major and minor; `check_c_compiler(output)` compares the version as an int tuple and refuses (code 2) gcc, MinGW, clang, zig, cl 14.2 and a missing line with the message `... MSVC 14.3 or newer ... Visual Studio Build Tools 2022 or newer ... "Desktop development with C++"`; `_build` no longer reads the options value; docstring and comment updated. `read_nuitka_options` still requires one non-empty `--msvc=` line.
- Tests: accepted cl 14.3, 14.4, 14.5 and 15.0 through the whole fake build (Nuitka command carries `--msvc=latest`); refused gcc, mingw, clang, zig, old-msvc and no-line; the preflight ignores the options value (`--msvc=14.4` with cl 14.5 builds); no-msvc and empty-msvc option files are refused; the real options file has exactly one `--msvc=` line.
- Docs: README Development paragraph, CLAUDE.md (Python Environment bullet and the three Building and Releasing bullets) and the release workflow comment say 2022 or newer / MSVC 14.3 or newer. The docs tests pin the wording. `runs-on` lines and `.planning/phases` are unchanged.

## Deviations from Plan

None - plan executed as written. The RED step for Task 2 was run but, as the plan describes one docs commit, the docs test change and the docs edits are in the same commit.

## Verification

- Quick gate (`pytest -x -q`): 6782 passed, 4 skipped (symlink privilege and real-config skips; within the skip budget).
- Prepublish scan clean before each of the three commits.
- Line endings unchanged (README.md, CLAUDE.md, tests/test_docs_split.py CRLF; the rest LF).
- No push, tag, workflow run, build or install.

## Known Stubs

None.

## Self-Check: PASSED

Commits d3c85f8, 56a0a8e and 1b5a83f exist on main; all edited files exist.
