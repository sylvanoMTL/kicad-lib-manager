---
phase: 21-windows-installer-and-release
plan: 12
subsystem: release
tags: [github-actions, release-workflow, nsis, sha256, ci-installer-check, nuitka]

requires:
  - phase: 21-windows-installer-and-release
    provides: "21-09 and 21-10 the build script, the uninstall list and the installer for Nuitka's flat folder; 21-11 the measured first real build"
provides:
  - "The tag-triggered release workflow: a read-only build job and the one release job with the write permission"
  - "scripts/build_installer.py --expect-tag, --print-version and dist/release-notes.md"
  - "packaging/release-notes.md, the notes template (SHA-256 check, SmartScreen, Smart App Control, Git)"
  - "scripts/check_installer.py, the CI-only installer check that can never run on the owner's account"
affects: [21-13, 21-14, 21-15]

plan_head_before: 6ee269f0acf97dffc3d8e710e4349e850e4c18a9
plan_head_after: 25fc9192a9b164e4e41bc00ead943c13d7adc8e9

actuals:
  tokens: 18600
  tasks: 2
  commits: 3

tech-stack:
  added: []
  patterns:
    - "workflow text checks with no YAML library: job blocks cut by their two-space key, comment lines stripped, every needle must occur exactly once"
    - "an installer check whose every effect (process, registry, mutex) goes through one System class, so a test runs the whole check against a model of the installer"

key-files:
  created:
    - .github/workflows/release.yml
    - packaging/release-notes.md
    - scripts/check_installer.py
    - tests/test_release_workflow.py
    - tests/test_check_installer.py
  modified:
    - scripts/build_installer.py
    - tests/test_build_installer.py

key-decisions:
  - "The release notes template is read and test-filled in the prerequisite stage (exit 2), so a bad template stops the build before the 8-minute compile, not after it"
  - "The uninstaller's _?= argument is never quoted: NSIS reads it verbatim to the end of the command line, so check_installer builds the Windows command line itself (command_line) instead of letting subprocess quote a path with spaces"
  - "check_installer.main takes an extra system and root keyword so a test can run the whole check against a model of the installer; the plan's runner and which seams still work"

requirements-completed: [PKG-05, PKG-02, PKG-03]

coverage:
  - id: D1
    description: "A v* tag builds, checks and publishes with least privilege: top-level read-only token, the only write permission on the release job, actions pinned by major tag, no cache, a 45-minute build, a pushed-tag-only release job"
    requirement: PKG-05
    verification:
      - kind: unit
        ref: "tests/test_release_workflow.py (triggers, only_the_release_job_can_write, actions_are_pinned_by_major_tag, build_job_has_time_and_no_cache, release_job_runs_only_for_a_pushed_tag, build_job_order, nothing_risky, no_bash_after_git_is_hidden)"
        status: pass
    human_judgment: false
  - id: D2
    description: "A mislabelled or clobbering publish is impossible: the tag must equal v<version> in the build and again in the release job, the checksum is verified on the downloaded bytes, an existing release fails the job, and the publish uses --verify-tag with the notes file"
    requirement: PKG-05
    verification:
      - kind: unit
        ref: "tests/test_release_workflow.py (tag_must_equal_the_version, checksum_is_checked_before_publishing, existing_release_is_never_replaced, publish_uses_verify_tag_and_the_notes); tests/test_build_installer.py (expect_tag_*, print_version)"
        status: pass
    human_judgment: false
  - id: D3
    description: "The release notes are filled from a tracked template with the version, installer name and SHA-256, and say what unsigned means (Get-FileHash, SmartScreen More info / Run anyway, Smart App Control, Git for Windows)"
    requirement: PKG-05
    verification:
      - kind: unit
        ref: "tests/test_build_installer.py (release_notes_are_written, release_notes_removed_on_failure, the_real_release_notes_say_what_users_need, missing and bad template refuse before compiling)"
        status: pass
    human_judgment: false
  - id: D4
    description: "check_installer refuses everywhere but the GitHub Actions Windows runner, so it can never install on the owner's account"
    requirement: PKG-02
    verification:
      - kind: unit
        ref: "tests/test_check_installer.py (refuses_outside_github_actions, refuses_on_a_non_windows_runner, git_hidden_refuses_*)"
        status: pass
      - kind: other
        ref: "env/Scripts/python.exe scripts/check_installer.py: exit 2, one line starting `check_installer: `; reg query HKCU\\Software\\KiCadLibraryManager finds no key"
        status: pass
    human_judgment: false
  - id: D5
    description: "The check's logic (fresh install, selftest, repair, running-app and downgrade refusals, upgrade through the old uninstaller, uninstall keeping settings, the Git-hidden pass) holds against a model of the installer"
    requirement: PKG-03
    verification:
      - kind: unit
        ref: "tests/test_check_installer.py (a_normal_run_passes_every_check, the_git_hidden_run_*, an_old_uninstaller_that_forgets_its_file_fails_the_upgrade, another_refusal_code_fails_with_both_numbers)"
        status: pass
    human_judgment: false
  - id: D6
    description: "That the real installer behaves as the model says on the real runner (exit codes 4 and 5, the unquoted _?= argument, the old uninstaller running first, Git hiding)"
    verification: []
    human_judgment: true
    rationale: "Nothing here may run the installer on this account; the first real run is the owner's dry run of the workflow (plan 21-14) and the D-05 hand test"

duration: 10min
completed: 2026-12-06
status: complete
---

# Phase 21 Plan 12: The release workflow and the CI installer check Summary

**A `v*` tag now has a workflow that tests, builds with Nuitka, checks the installer (with Git present and hidden) and publishes it with its SHA-256 through a release job that alone holds the write token, refuses a tag that is not `v<version>`, refuses to replace an existing release and publishes with `--verify-tag`; a CI-only `check_installer.py` covers install, repair, refusals, upgrade through the old uninstaller and uninstall, and refuses to run anywhere but the GitHub Actions Windows runner.**

## Performance

- **Duration:** about 10 min of work after reading (start 2026-12-06T10:09:00Z, end 10:19Z); the quick gate took 108 s
- **Tasks:** 2 (a tracer and an auto task, both with tests)
- **Files:** 5 created, 2 modified (7 files, 1437 lines added)
- **Commits:** 3 (measured: `7c88c8a` test, `4dee2a6` feat, `25fc919` feat), plus the docs commit that holds this SUMMARY

## Accomplishments

- **The workflow** `.github/workflows/release.yml` (LF). Triggers: `v*` tags and `workflow_dispatch` only. Top-level token `contents: read`.
  - Job `build` (windows-latest, 45 minutes, output `version`), steps in order: Keep line endings as committed, checkout, setup-python 3.14 (no cache option), Install test dependencies, Quick test run, Read the version (`--print-version`), Install NSIS (`choco install nsis --version=3.13.0`), Build the installer (`--expect-tag "$GITHUB_REF_NAME"` on a tag, a plain build otherwise), Check the installer, Hide Git (pwsh: rename `%ProgramFiles%\Git`, delete the HKLM key, fail with the path if `git` still answers), Check the installer without Git (default shell, never bash), upload-artifact `installer` (installer, `.sha256`, notes; `if-no-files-found: error`).
  - Job `release` (ubuntu-latest, 10 minutes, `contents: write`, only for `github.event_name == 'push'` on a `refs/tags/v` ref, `needs: build`): download-artifact, then one step that checks `test "$GITHUB_REF_NAME" = "v$VERSION"`, runs `sha256sum -c` on the downloaded bytes and runs `gh release view`, exiting 1 when the release exists; then `gh release create ... --verify-tag --notes-file release-notes.md`. No `--clobber`, no upload to an existing release, no `secrets.`, no `pull_request_target`, no third-party action, no cache of any kind.
- **The build script** gained `--print-version`, `--expect-tag TAG` (exit 2 before any command or download unless TAG is `v<version>`) and `dist/release-notes.md`, filled from `packaging/release-notes.md` with `string.Template` (`$version`, `$installer`, `$sha256`); the notes file is removed before a build and on any failure like the installer and checksum.
- **The notes template** says what the app is, how to install, how to check the download with `Get-FileHash`, the SmartScreen `More info` / `Run anyway` path, that Smart App Control blocks unsigned apps and must be off, that Git for Windows is needed for the catalog and the Commit steps, and how to uninstall.
- **`scripts/check_installer.py`** (stdlib only, `winreg` and `ctypes` imported inside functions). Guard first: `GITHUB_ACTIONS=true`, `RUNNER_OS=Windows` and win32, else one stderr line and exit 2 with nothing started (verified on this machine: exit 2 and no `HKCU\Software\KiCadLibraryManager` key afterwards). Normal run: clean start, fresh install (keys, flat folder, shortcuts, GitAtInstall), installed selftest, repair (user note kept), running app (the app's mutex held: installer and uninstaller must exit with the expected 5, exe and keys unchanged), downgrade refused (older installer compiled here with `/DUNINSTALL_LIST=`, expected 4), upgrade over the older build (`old-build-only.txt` removed by the old uninstaller; user note, settings marker and desktop shortcut kept; selftest again), uninstall keeps settings (files, keys and shortcuts gone; markers and the user note kept). `--git-hidden`: Git must already be gone (exit 2 naming the path otherwise), then fresh install with `GitAtInstall` exactly `not found`, the installed `--selftest --selftest-expect-no-git`, and an uninstall. The actual refusal exit codes are printed (`check_installer: info: ... exit code N`); a wrong one fails naming both numbers (confirms Assumption A4 on the first runner run).

## Task Commits

1. **Task 1: tracer (tag check, notes, workflow)** - `7c88c8a` (test, RED: the tests alone, failing for the missing workflow, notes template and flags), `4dee2a6` (feat, GREEN)
2. **Task 2: the CI-only installer check** - `25fc919` (feat; tests and script in one commit, see Deviations)

**Plan metadata:** the docs commit after this file.

## Decisions Made

- The notes template is checked in the prerequisite stage (a missing file or an unknown placeholder is exit 2 before the compile), because failing after an 8-minute build for a typo would waste a run.
- `uninstall.exe /S _?=<dir>` is run through a command line that this script builds: Python's list quoting would wrap `_?=<dir with spaces>` in quotes, and NSIS reads that argument verbatim to the end of the line (its own installer passes it unquoted). `command_line()` leaves only that argument unquoted.
- `check_installer.main` takes `system` and `root` keywords beyond the plan's `runner` and `which`, so a test can run the entire check against a model of the installer (the model's refusal codes, shortcuts, keys and uninstall list). The plan's seams work unchanged.
- The release job's two steps each carry `GH_TOKEN: ${{ github.token }}` in their own `env`, not at job level, so the token is exported to exactly the two steps that run `gh`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] The workflow test file's last test belongs to Task 2**
- **Found during:** Task 1 (the Task 1 verify command runs the whole `tests/test_release_workflow.py`, which I had first written with the Task 2 test `test_installer_check_script_exists_with_its_flag`)
- **Issue:** that test needs `scripts/check_installer.py`, which Task 1 does not create, so the Task 1 verify could not pass.
- **Fix:** removed it from the Task 1 GREEN commit and added it back in the Task 2 commit, where the plan lists it.
- **Files modified:** tests/test_release_workflow.py
- **Verification:** the Task 1 verify command (118 passed) and the Task 2 one (42 passed)
- **Committed in:** `4dee2a6`, `25fc919`

**2. [Rule 1 - Bug] A workstation-style path in a test**
- **Found during:** Task 2 (the pre-commit scan)
- **Issue:** `tests/test_check_installer.py` held a literal drive path into a Users folder; the prepublish scan blocks that.
- **Fix:** the test builds its folder under `tmp_path` with spaces in the names.
- **Verification:** `prepublish_scan: clean`
- **Committed in:** `25fc919` (the scan ran before the commit, so no commit held the path)

### Process note

- Task 2 is marked `tdd="true"` but I wrote its script and tests together and committed them once; there is no separate RED commit for it (Task 1 has one). The tests were run against the finished script only, so Task 2's RED step was not observed. The model-based tests do fail when the model misbehaves (for example `test_an_old_uninstaller_that_forgets_its_file_fails_the_upgrade`).
- NSIS 3.12 is installed here and the workflow pins 3.13.0, as the plan says; nothing in the build depends on the difference.

**Total deviations:** 2 auto-fixed (1 blocking, 1 bug) plus the process note above. **Impact:** none on the plan's result.

## Issues Encountered

None that stopped work. The quick gate is green: **6762 passed, 4 skipped** in 108 s (the four skips are the symlink-privilege and real-KiCad-config skips that were already there; the budget is 10).

## What this plan could not verify (by design)

- Nothing was pushed, tagged, run on GitHub or released; no workflow run was started, and the installer and uninstaller were never started on this account.
- `check_installer.py` has never run against the real installer. Its logic is tested against a model, so what is unconfirmed is whether the model matches NSIS and Windows: the exit codes 4 and 5 under `/S`, the verbatim `_?=` argument, the `Local\` mutex being visible across the processes of one runner step, the Git hiding by rename (a `Git` folder renamed in Program Files needs the runner user's administrator rights, Assumption A6) and `makensis` finding its includes when run from `packaging/`. The first workflow dry run (plan 21-14) is the test; every expectation fails with a one-line reason that names the check.
- The workflow YAML parses (checked with a YAML reader outside the project environment), but no GitHub Actions run has read it; the `download-artifact` layout (files land at the top of the working folder because the upload paths share the `dist/` ancestor) follows the documented behaviour and is also first proven by the dry run.

## Known Stubs

None.

## Threat Flags

None. The new surface (workflow token, release publish, an installing script) is the plan's own threat model; the mitigations are in the tests named above (T-21-34 to T-21-38, T-21-61).

## User Setup Required

None - no external service configuration required. The owner's own steps (push, tag, `gh workflow run`) stay closed until plans 21-14 and 21-15.

## Next Phase Readiness

- Ready for 21-13. The dry run of this workflow (`workflow_dispatch`) and the real tag are the owner's, at the checkpoints of 21-14 and 21-15.

## Self-Check: PASSED

- Files exist: `.github/workflows/release.yml`, `packaging/release-notes.md`, `scripts/check_installer.py`, `tests/test_release_workflow.py`, `tests/test_check_installer.py` (and the two modified files) are on disk and tracked.
- Commits `7c88c8a`, `4dee2a6`, `25fc919` are ancestors of HEAD; the SUMMARY's `commits: 3` comes from `git rev-list --count` against the recorded `plan_head_before`.
- All acceptance greps of both tasks printed their expected counts (1, 1, 1, 1, 0, 0, 2, 4 for Task 1; at least 1 for the four Task 2 greps and 5 for the test names); `--print-version` printed `3.0.0`; `scripts/check_installer.py` exited 2 on this machine and the HKCU key stayed absent.
- The two tasks' automated commands pass and the quick gate is green (6762 passed, 4 skipped).

---
*Phase: 21-windows-installer-and-release*
*Completed: 2026-12-06*
