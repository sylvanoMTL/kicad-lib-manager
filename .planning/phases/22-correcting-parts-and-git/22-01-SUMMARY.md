---
phase: 22-correcting-parts-and-git
plan: 01
subsystem: ui
tags: [git, commit-step, plain-language, pyside6, pytest, ast-scan]

requires:
  - phase: 06-commit-step
    provides: probe_commit, run_commit, CommitProbe and the CommitPanel state machine this plan rewords
  - phase: 13-migration
    provides: check_custom (the migration precheck) that shares the identity and repository sentences
provides:
  - kicad_lib_manager/gittexts.py, the one source of the Git sentences of the Commit step, the migration precheck and the later Git windows
  - kicad_lib_manager/counts.py, the one counting helper (zero, one, many)
  - probe state no_identity with CommitProbe.no_commits and CommitProbe.detached, and Issue code commit.no_identity
  - the branch line decided from probe fields (new repository, not main, not on a branch, could not be read)
  - tests/test_plain_language.py, the banned-word scan that later plans extend through SCANNED
affects: [22-02, 22-03, 22-04, 22-10, 22-13, commit-changes-window, git-name-and-email-window, history-window, remote-window]

actuals:
  tokens: 25800
  tasks: 3
  commits: 3

tech-stack:
  added: []
  patterns:
    - "One sentence, one constant: user-facing Git text lives in gittexts.py and is read by every surface"
    - "AST scan of string constants (f-strings joined whole) against a banned-word tuple, SCANNED extended per plan"
    - "The panel decides the branch line from CommitProbe fields, never from words in the reason"

key-files:
  created:
    - kicad_lib_manager/gittexts.py
    - kicad_lib_manager/counts.py
    - tests/test_counts.py
    - tests/test_plain_language.py
  modified:
    - kicad_lib_manager/importer/commit_step.py
    - kicad_lib_manager/importer/migration/precheck.py
    - kicad_lib_manager/widgets/commit_panel.py
    - kicad_lib_manager/widgets/help_dialog.py
    - tests/test_commit_step.py
    - tests/test_commit_panel.py
    - tests/test_import_dialog.py
    - tests/test_migration_dialog_run.py
    - tests/test_migration_precheck.py
    - tests/test_help_dialog.py
    - tests/test_layering.py
    - tests/test_importer_layering.py

key-decisions:
  - "The identity sentence is one constant (gittexts.IDENTITY_UNKNOWN) shown word for word by the Commit step strip (glyph only), the migration refusal (no 'The migration cannot start:' in front) and the log"
  - "probe_commit reads branch and head right after the repository checks and before the unfinished-step and identity checks, so every probe that gets that far carries branch, head, no_commits and detached"
  - "A missing name and email is its own probe state no_identity (a WARNING Issue commit.no_identity), not 'unavailable'; _precheck refuses it with an ERROR Issue of the same code and text"
  - "Not-pushed lines: Custom without a remote reads the 9b no-remote sentence for now (plan 22-13 refines it); the parent repository always reads the parent sentence"

patterns-established:
  - "gittexts constants and one-line functions for every 9b row; commit_step, precheck and later windows import them"
  - "test_plain_language.SCANNED: each later plan appends its window module"

requirements-completed: [GIT-01, GIT-04]

coverage:
  - id: D1
    description: "A new collection on an account without a Git name and email shows its branch (main, no commits yet) and one plain sentence in the Commit step, the migration refusal and the log, with Check again"
    requirement: "GIT-01"
    verification:
      - kind: unit
        ref: "tests/test_commit_step.py#test_probe_without_identity_still_names_the_branch"
        status: pass
      - kind: unit
        ref: "tests/test_commit_step.py#test_run_commit_without_identity_refuses_with_the_same_sentence"
        status: pass
      - kind: unit
        ref: "tests/test_commit_panel.py#test_panel_no_identity_strip_branch_and_check_again"
        status: pass
      - kind: unit
        ref: "tests/test_migration_precheck.py#test_unknown_identity_refuses"
        status: pass
    human_judgment: false
  - id: D2
    description: "The branch line has four plain texts (main, main (no commits yet), not main in amber, not on a branch with the old commit) and 'could not be read' only for an unreadable repository"
    requirement: "GIT-01"
    verification:
      - kind: unit
        ref: "tests/test_commit_panel.py#test_panel_branch_line_texts"
        status: pass
      - kind: unit
        ref: "tests/test_commit_panel.py#test_panel_branch_line_never_reads_the_reason"
        status: pass
    human_judgment: false
  - id: D3
    description: "Every section 9b text of the Commit step and the migration precheck is reworded in plain words and no Commit-step text a user can read holds a banned word"
    requirement: "GIT-01"
    verification:
      - kind: unit
        ref: "tests/test_plain_language.py#test_commit_step_texts_use_plain_words"
        status: pass
      - kind: unit
        ref: "tests/test_plain_language.py#test_shared_sentences_use_plain_words"
        status: pass
      - kind: unit
        ref: "tests/test_commit_step.py (slow module, --full)"
        status: pass
      - kind: unit
        ref: "tests/test_migration_precheck.py (slow module, --full)"
        status: pass
    human_judgment: false
  - id: D4
    description: "One counting helper gives 0 parts, 1 part, 2 parts and the library count forms; equal to the existing table_generator helper"
    requirement: "GIT-04"
    verification:
      - kind: unit
        ref: "tests/test_counts.py"
        status: pass
    human_judgment: false
  - id: D5
    description: "The User Guide Commit section and the migration page use the new parent-repository, not-on-a-branch and push words"
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_help_commit_texts_use_plain_words"
        status: pass
    human_judgment: true
    rationale: "Whether the reworded User Guide paragraphs read well to a new user is a judgment; the test only pins the words and the absence of jargon"

duration: 28min
completed: 2026-12-07
status: complete
commits: 3
plan_head_before: 41dbf6d66a177a726c808c19081c30c8cfe4b252
plan_head_after: beb4950b2478b30114c9b26a1fd32aa30f7078ea
---

# Phase 22 Plan 01: Plain Commit Step and the Shared Git Texts Summary

**The Commit step names a new collection's branch and tells a user without a Git name and email, in one sentence from one constant, to open Git > Git Name and Email...; every Commit-step sentence with HEAD, work tree, origin or ref is reworded, and a banned-word scan keeps it so.**

## Performance

- **Duration:** 28 min
- **Started:** 2026-12-07T14:11:52Z
- **Completed:** 2026-12-07T14:40:00Z
- **Tasks:** 3
- **Files modified:** 16 (4 created, 12 modified)

## Accomplishments

- `gittexts.py` holds the identity sentence and every section 9b sentence of the Commit step and the migration precheck; `commit_step.py`, `precheck.py` and the panel read them (no second wording).
- A repository with no Git name and email now probes to state `no_identity` after the branch is read: the strip is the glyph and the sentence, `Check again` shows, Commit stays off, the message stays editable, and `_precheck` refuses with the same text under `commit.no_identity`. The migration refuses with exactly that sentence.
- The branch line reads from `CommitProbe.branch`, `no_commits`, `detached`, `head` and `not_main` only: `Custom branch: main`, `Custom branch: main (no commits yet)`, `Custom branch: {name} (not main)` (amber), `Custom is not on a branch (old commit {short})`, `Custom branch: could not be read`.
- Parent option, parent-only button, step text, not-pushed lines, diff titles and side labels, the missing-Git text, the unfinished-commit lines and the fallback branch name are plain words (UI-SPEC 9b plus the planner extension).
- `counts.py` (plural, library_count, library_list, library_sentence, library_counts, names) and `tests/test_plain_language.py` (BANNED, SCANNED, user_texts; the scan finds 28 offences in the old three modules and 0 now).
- The User Guide Importing Parts Commit section and the Migrating page use the new words.

## Task Commits

1. **Task 1: Tracer, new collection without a Git name and email** - `6a55aaa` (feat)
2. **Task 2: Every section 9b text and the other Commit-step jargon** - `6f4e98d` (feat)
3. **Task 3: Counting helper, banned-word scan, User Guide Commit section** - `beb4950` (feat)

The tracer gate (auto, end-of-phase mode, automated-only verify) was re-run end to end after Task 1: 73 tests selected by the plan's `-k`, all passed; then the whole of the five named modules (285 tests with test_migration_dialog_run and test_commit_gate_panel) passed before expanding.

## Files Created/Modified

- `kicad_lib_manager/gittexts.py` - the shared Git sentences (constants and one-line functions)
- `kicad_lib_manager/counts.py` - the counting helper
- `kicad_lib_manager/importer/commit_step.py` - `CommitProbe.no_commits/detached`, state `no_identity`, `_repository_unavailable` / `_busy_unavailable` (the combined `_custom_unavailable` is gone), `_git_problem`, plain texts
- `kicad_lib_manager/importer/migration/precheck.py` - identity sentence alone, other refusals keep "The migration cannot start: "
- `kicad_lib_manager/widgets/commit_panel.py` - branch line, `no_identity` strip and Check again, new parent labels
- `kicad_lib_manager/widgets/help_dialog.py` - Commit section and migration page wording
- Tests: moved and new pins in test_commit_step, test_commit_panel, test_import_dialog, test_migration_dialog_run, test_migration_precheck, test_help_dialog, test_layering, test_importer_layering; new test_counts, test_plain_language

## Constants of gittexts.py

`IDENTITY_UNKNOWN`, `GIT_NOT_FOUND`, `NOT_A_REPOSITORY`, `UNFINISHED_STEP`, `UNFINISHED_STEP_PARENT`, `VERSION_UNKNOWN`, `NO_MAIN_BRANCH`, `PARENT_NOT_ON_A_BRANCH`, `NOTHING_TO_SWITCH` (a `{branch}` template), `NOT_ON_A_BRANCH_COMMIT`, `MIGRATION_NOT_ON_A_BRANCH`, `SWITCH_FAILED`, `NOT_PUSHED_NO_REMOTE`, `NOT_PUSHED_PARENT`; functions `too_old(needed, found)`, `detached_refused(short)`, `detached_offer(short, ahead, creates_main)`, `detached_behind(short)`, `unfinished_timeout(short)`, `unfinished_failure(short, exit_code=None)`, `not_pushed(ahead)`.

## Texts reworded beyond the 9b table (planner extension)

`ALREADY_IN_HEAD` now `Already committed as they are, so not in this commit: `; parent-only button `Commit in Parent Only`; parent step text `Committing in the parent repository...`; diff titles `{path} - last commit vs before this import` / `... - last commit vs now`; side labels `(last commit)` / `(not in the last commit)`; the two read failures `Could not read the last commit: ...`; `The file matched the last commit before this import.`; unfinished step in the parent; commit timeout `Commit in Custom did not finish within 300 s; nothing was committed. Close other programs that use Custom, then try again.`; missing Git in the Commit step; fallback branch name `unknown`; the not-pushed lines.

## Tests whose pins moved

- tests/test_commit_step.py: IDENTITY_REASON, STALE_REASON, the busy/merge unavailable reasons (now `UNFINISHED_IN_CUSTOM`), not-a-repository, old git, missing git, no main, detached offer/refused/origin-main reasons, parent states, run_commit detached and parent-not-ok refusals, UNFINISHED (timeout, slow hook), ALREADY, not-pushed lines, diff titles; identity probes now expect `no_identity`; `test_unavailable_probe_leaves_defaults` now uses an old-git fake (an identity fake is `no_identity` now).
- tests/test_commit_panel.py: parent label, `Commit in Parent Only` (three places), step text, offer-switch branch line.
- tests/test_import_dialog.py: parent label, not-pushed line, fabricated probe reasons and diff titles; tests/test_migration_dialog_run.py: fabricated probe reason.
- tests/test_migration_precheck.py: identity text exact; detached text; new version-unknown, not-a-repository and unfinished-step tests.
- tests/test_help_dialog.py: parent label, claims; new `test_help_commit_texts_use_plain_words`.

## Decisions Made

See key-decisions. Also: `gittexts` imports `counts` (allowed in `tests/test_layering.py`), so the shared sentences count commits through the one helper.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug-in-pins] Existing tests that depended on the old states and text**
- **Found during:** Task 1 and Task 2 test runs
- **Issue:** `test_unavailable_probe_leaves_defaults` used an identity fake to build an "unavailable" probe, which is now state `no_identity`; the offer-switch panel test pinned the old detached branch line.
- **Fix:** the first test uses an old-git fake (still "unavailable", same defaults assertions); the second pins the new branch line.
- **Files modified:** tests/test_commit_step.py, tests/test_commit_panel.py
- **Commit:** 6a55aaa

### Plan-versus-code notes (no behaviour change)

- `_custom_unavailable` (version, plan errors, toplevel, busy, identity) was split into `_repository_unavailable` and `_busy_unavailable` and the combined function removed (it had no caller left); `_precheck` keeps the same check order.
- `NOTHING_TO_SWITCH` is a `{branch}` template string (formatted with `str.format`), the plan listed it among the constants.
- `unfinished_failure(short, exit_code=None)`: the `(exit code N)` part appears only when Git ran and returned a code; when the run was an Issue it is left out.
- `not_pushed(ahead)` takes the ahead count (or None) and `NOT_PUSHED_PARENT` stands for the parent; `commit_step._not_pushed(upstream, *, parent=False)` lost its `where` and `branch` arguments.
- `GIT_NOT_FOUND` and `UNFINISHED_STEP_PARENT` were added to gittexts (the plan listed the sentences, not their names); `commit_step._git_problem(issue)` maps `git.not_found` to the plain text and leaves gitops' own text untouched.
- In the precheck an unknown Git version reads `VERSION_UNKNOWN` and an old one `too_old(...)` (the old code used one sentence with "unknown").
- The no_identity probe also sets `not_main` and `parent_mode` (from `_parent_mode`); other unavailable probes after the branch read now carry branch, head, no_commits and detached as well.
- Task 2's gittexts used a private commit counter that Task 3 replaced with `counts.plural`, because counts.py is Task 3's file.

**Total deviations:** 1 auto-fixed pin (Rule 1) plus the notes above. **Impact:** none on behaviour; every state that refused before still refuses with the same codes and order.

## Issues Encountered

None.

## Known Stubs

None. (The Not-pushed line for Custom without a remote is provisional on purpose: plan 22-13 teaches it the difference between no remote and a remote nothing was pushed to yet.)

## Next Phase Readiness

For the later plans of Phase 22:

- Use `gittexts` and `counts` for every Git sentence and count; do not write a second wording. `tests/test_plain_language.py::SCANNED` must get each new window module (add the path relative to `kicad_lib_manager/`).
- `CommitProbe.no_commits` and `CommitProbe.detached` exist for every probe that read the branch; the panel never searches the reason text. State `no_identity` shows `Check again`; the `Git Name and Email...` button beside it is plan 22-10's.
- `tests/test_counts.py::test_library_counts_equals_the_table_generator_form` compares `counts.library_counts` with the old helper; plan 22-03 lets the three old helpers delegate to counts, then that test can compare against fixed strings.
- `_isolate_identity(monkeypatch, repos, home, custom=None)` in tests/test_commit_step.py builds an account without a Git name and email, also for a loose collection built with `_loose_collection`.
- The strip texts of the panel for `unavailable` / `refused` / `gated` still carry the `Commit unavailable: ` / `Commit refused: ` prefixes; only `no_identity` has none.
- The panel's "Parent repo:" label and "Parent bump also includes ..." note were left as they were (no banned word, not in 9b).

## Threat Flags

None. No new network endpoint, auth path, file access or schema surface; every label stays plain text.

## Self-Check: PASSED

- Created files exist: gittexts.py, counts.py, tests/test_counts.py, tests/test_plain_language.py.
- Commits 6a55aaa, 6f4e98d, beb4950 are on `main` and ancestors of HEAD.
- Quick gate: 6851 passed, 4 skipped (the skip budget is 10); plan modules with `--full`: 285 + 315 + 13 + 40 passed.
