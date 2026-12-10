# Roadmap: KiCad Part Importer

## Milestones

- ✅ **v1.0 Part Importer** — Phases 1-7 (shipped 2026-10-25) — [archive](milestones/v1.0-ROADMAP.md)
- ✅ **v2.0 Atomic Libraries** — Phases 8-13 (shipped 2026-11-13) — [archive](milestones/v2.0-ROADMAP.md)
- 🚧 **v3.0 Public Library Manager** — Phases 14-21 (in progress)

## Phases

<details>
<summary>✅ v1.0 Part Importer (Phases 1-7) — SHIPPED 2026-10-25</summary>

- [x] Phase 1: Foundation (6/6 plans) — completed 2026-10-18
- [x] Phase 2: Hardening Existing Code (9/9 plans) — completed 2026-10-19
- [x] Phase 3: Package Intake and Naming (10/10 plans) — completed 2026-10-19
- [x] Phase 4: Plan and Install Core (13/13 plans) — completed 2026-10-20
- [x] Phase 5: Import UI and Post-Install (11/11 plans) — completed 2026-10-22
- [x] Phase 6: Git Commit Step (8/8 plans) — completed 2026-10-23
- [x] Phase 7: SnapEDA and SamacSys Adapters (13/13 plans) — completed 2026-10-24

</details>

<details>
<summary>✅ v2.0 Atomic Libraries (Phases 8-13) — SHIPPED 2026-11-13</summary>

**Milestone Goal:** Every own part lives in an `Atomic_<KiCad stem>` library and is guaranteed atomic, whether it came through the importer or was made by hand. The existing parts are migrated in one clean commit, and the test suite no longer depends on the workstation.

- [x] Phase 8: Test Isolation and KiCad 10 (6/6 plans) — completed 2026-10-26
- [x] Phase 9: Atomic Rule Check and Scan Detection (9/9 plans) — completed 2026-10-26
- [x] Phase 10: Importer on the Atomic Scheme (30/30 plans) — completed 2026-10-29
- [x] Phase 11: Commit Gate and Commit Panel Fixes (17/17 plans) — completed 2026-11-01
- [x] Phase 12: Import Flow Fixes and Case-Sensitive Re-test (21/21 plans) — completed 2026-11-11
- [x] Phase 13: Atomic Migration and KiCad Setup (28/28 plans) — completed 2026-11-13

Quick task 261027-gg7 (saved scan reused at startup, Rescan this library) is archived in `milestones/v2.0-quick/`.

</details>

### 🚧 v3.0 Public Library Manager (In Progress)

**Milestone Goal:** Make the KiCad Library Manager a public app that anyone can install, working on a library collection kept outside the app's own code.

The phases follow the owner's fixed order, one phase per area. Phase 14 speeds up the test suite first, so every later phase runs a suite that fits the GSD test gate, and it installs the worker isolation that Phase 15 relies on. Phase 15 lets the app run outside its own repo on a library folder it resolves or the user chooses, and create a new empty collection; it carries the milestone's largest refactor. The owner runs Phases 14-15 autonomously (`/gsd-autonomous --to 15`) and stops there. Phase 16 splits the public tool repo from the private library collection in an interactive session, because the app must already run outside the repo and the split touches the checkout KiCad reads. Phase 17 adds the library catalog and converts WurthElektronik, which can leave the collection repo only after the split. Phase 18 makes Generate Tables write project-local tables; it comes after the catalog so Add, Remove and Generate agree on what a project's table lists. Phase 19 regroups the menus once every new action exists. Phase 20 declares Python 3.14 the minimum before Phase 21 freezes the app and builds the installer. Until Phase 20 the code stays importable on Python 3.10+ (`tests/test_annotations_resolve.py`).

- [x] **Phase 14: Test Suite Speed-Up** - A quick parallel run fits the GSD test gate, and the full suite runs in parallel with the same results as the serial run (completed 2026-11-23)
- [x] **Phase 15: Choose Library Folder and New Collection** - The app runs from any folder on a library folder it resolves or the user chooses, and can create a new empty collection (completed 2026-11-23)
- [x] **Phase 16: Repo Split** - Public tool repo and private library collection split apart, with the owner's KiCad unchanged (interactive phase, not autonomous) (completed 2026-11-26)
- [x] **Phase 17: Library Catalog** - Add, update and remove third-party KiCad libraries from GitHub, from a curated list or by URL; WurthElektronik becomes a catalog entry (completed 2026-12-01)
- [x] **Phase 18: Project-Local Table Model** - Generate Tables writes project-local tables into the chosen KiCad project, never KiCad's global tables (completed 2026-12-04)
- [x] **Phase 19: Menu Regroup** - Menus regrouped into File / Libraries / KiCad / Settings / Help with the new actions placed and every shortcut unchanged (completed 2026-12-04)
- [x] **Phase 20: Python 3.14 Minimum** - Python 3.14 declared in pyproject, README and constraints, with a clear message on an older Python (completed 2026-12-05)
- [ ] **Phase 21: Windows Installer and Release** - Per-user NSIS installer with a Git check, built by one local command and on `v*` tags, attached to GitHub releases
- [x] **Phase 22: Correcting Parts and Git** (completed 2026-12-10)

## Phase Details

### Phase 14: Test Suite Speed-Up

**Goal**: The owner gets test results in minutes instead of half an hour: a quick parallel run fits the GSD test gate, and the full suite runs in parallel with exactly the results of the serial run
**Depends on**: Nothing (first v3.0 phase; v2.0 is shipped)
**Requirements**: TEST-04, TEST-05, TEST-06, TEST-07, TEST-08, TEST-09
**Success Criteria** (what must be TRUE):
  1. `pytest -m "not slow"` with parallel workers finishes in under 10 minutes on the workstation, so the GSD test gate (600 s default) can run it instead of timing out.
  2. The full suite runs in parallel (pytest-xdist) in at most half of the serial baseline measured with `--durations` (about 30 minutes for 9689 tests today), and gives the same pass and skip counts as the serial run ten times in a row.
  3. Every slow test (real git, Würth corpus, kicad-cli) carries the `slow` marker, and strict markers stay on, so an unregistered marker still fails the run.
  4. Parallel workers share one git template built once per run, no test reads or writes the real `settings.ini`, `%APPDATA%` or KiCad config, and a run that writes to the live library collection still fails.
  5. A hung test fails with a timeout that names it, instead of stalling the run.
**Research flags**: Standard; measure, do not research. D9 (worker count and distribution, `-n 6..8 --dist worksteal` or `-n 4 --dist loadfile`) is settled by measuring both and taking the faster one that passes ten green runs.
**Notes**: Measure first: a `--durations` baseline from three serial runs, the first discarded. Build the git template once under a FileLock in `tmp_path_factory.getbasetemp().parent` with finaliser cleanup; an autouse fixture redirects QSettings, `APPDATA`, `LOCALAPPDATA` and `HOME` and clears `KICAD_LIB_GITHUB`; per-worker guard message; `xdist_group` for the kicad-cli and Würth tests; a short `--basetemp`. Dev-only dependencies: pytest-xdist 3.8.0, pytest-timeout 2.4.0 pinned (2.5.0 was yanked), filelock. Runs autonomously together with Phase 15. PITFALLS.md 1-7.
**Plans**: 6/6 plans complete

Plans:
**Wave 1**
- [x] 14-01-PLAN.md — Tracer: pinned xdist/timeout plugins, quick-run defaults, `--full`, one shared git template per run, timeout meta-tests

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 14-02-PLAN.md — Real-git tests marked `slow`, with a tripwire that fails any unmarked one
- [x] 14-03-PLAN.md — `measure.py` and `MEASURE.md`: serial reference, -n/--dist matrix, quick timing, ten-run check

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 14-05-PLAN.md — Per-test user-state isolation, run-level user-state guard, live Custom/ guard under xdist

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 14-04-PLAN.md — Marker meta-tests and the slow set closed against BASELINE.md's 50 slowest

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 14-06-PLAN.md — Test docs (quick and full commands) and the measured -n/--dist in addopts
**UI hint**: no

### Phase 15: Choose Library Folder and New Collection

**Goal**: The app runs from any folder on a library collection it resolves or the user chooses, never on its own code folder, and a new user can create an empty collection and import and commit a first part in it
**Depends on**: Phase 14 (fast parallel suite and the isolation fixture that redirects settings, `%APPDATA%` and the KiCad variables)
**Requirements**: ROOT-01, ROOT-02, ROOT-03, ROOT-04, ROOT-05, ROOT-06, ROOT-07, ROOT-08, ROOT-09, ROOT-10, ROOT-11, ROOT-12
**Success Criteria** (what must be TRUE):
  1. Started from a folder outside any collection, the app scans and writes only the library folder it resolved, in the order `--library-root` / `KICAD_LIBMGR_ROOT` override, then the folder the user chose (remembered in settings), then KiCad's `KICAD_LIB_GITHUB`, then the first-run prompt; the main window shows the current library folder.
  2. User can switch with File > Choose library folder... (refused while a scan or import runs), return with "Use KiCad's folder", pick a recent folder under File, and open the current folder in Windows Explorer; every switch rescans. A chosen folder is checked (exists, writable, collection layout, path length) before use, and a remembered folder that was deleted falls back to the next choice with a log line.
  3. With no folder resolved, a first-run window offers KiCad's folder, an existing collection, or a new one. A new collection gets `Custom/Symbols`, `Custom/Footprints/Atomic_Footprints.pretty`, `Custom/3DModels`, git init, `.gitignore` and a README; a non-empty folder, a drive root or Program Files is refused.
  4. In a new collection a first part imports and commits end to end with no parent option shown; in the owner's collection the commit still bumps the `Custom` gitlink in the parent repo.
  5. The KiCad path variables for the chosen folder are offered through the existing `VAR: old -> new` confirmation and are never written without it.
**Research flags**: D3 was decided by the owner on 2026-11-22 (a chosen folder outranks `KICAD_LIB_GITHUB`, ROOT-02). D4 was decided by the owner on 2026-11-22: a new collection runs `git init -b main` inside `Custom/`, so the commit step's check that `Custom` is its own work tree still holds (`.gitkeep` in every skeleton folder, no automatic commit). The freeze-tool spike that research placed here is done in Phase 21 instead.
**Notes**: This phase carries the milestone's largest refactor: a Qt-free `collection.py` (folder-name constants, `source_of`, resolve / inspect / create), `MainWindow(library_root)` replacing the 17 `REPO_ROOT` sites and the five test-harness seams, `.git` pruning at any depth in the scanner and scan-cache walkers, the commit step's `parent_mode` (`none` | `gitlink`), and one `run_process()` helper (`CREATE_NO_WINDOW`) for `git init` and every later subprocess runner. The literal `Custom` (about 25 sites) moves to constants, held by a layering test. The legacy in-repo fallback stays until Phase 16. Runs autonomously with Phase 14 (`/gsd-autonomous --to 15`) and is not split further. PITFALLS.md 12, 13, 14, 25, 29 (path length over about 100 characters, deleted-folder rule, non-modal dialogs).
**Plans**: 16/16 plans complete (4 gap-closure plans after the automated UAT)

Plans:
**Wave 1**
- [x] 15-01-PLAN.md — Tracer: `--library-root` / `KICAD_LIBMGR_ROOT` start end to end; `collection.py` check and resolve; `MainWindow(library_root)`; the Library folder row and title
- [x] 15-02-PLAN.md — `procs.run_process` for every child process; `git init` allow-listed as `gitops.init_repository`
- [x] 15-03-PLAN.md — Commit step `parent_mode` (gitlink / none); the panel hides the parent option for a new collection
- [x] 15-04-PLAN.md — `.git` pruned at any depth in both walkers; path variables offered for any library folder; `would_change_path_vars`
- [x] 15-05-PLAN.md — `library/root` and `library/recent` settings; `configured_library_folder`; D-26 copy for the library folder

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 15-06-PLAN.md — `create_collection` with refusals and cleanup; the New Collection dialog
- [x] 15-07-PLAN.md — Folder switching: `_switch_root` and the busy guard, Recent Library Folders, Use KiCad's Folder, Open in Explorer, amber tag, post-switch path-variable offer
- [x] 15-12-PLAN.md — The literal `Custom` swept from the importer package; the AST guard's walk and importer half

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 15-08-PLAN.md — Choose Library Folder dialog and the first-run window
- [x] 15-09-PLAN.md — The literal `Custom` swept from the core, scanner and window modules; the guard completed for the whole package; collection in the layering map

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 15-10-PLAN.md — Choose Library Folder wiring, Change Folder..., empty-collection page, focus; full start order and first-run hand-off

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 15-11-PLAN.md — End-to-end new collection import and commit (real git, both shapes); User Guide and CLAUDE.md; UAT list

**Wave 6** *(gap closure after the automated UAT; blocked on Wave 5 completion)*
- [x] 15-13-PLAN.md — Gap 1 (main window): folder checks on daemon threads via `widgets/background.py`; a check blocked at close never a live QThread; child-process exit test
- [x] 15-14-PLAN.md — Gap 3: New Collection never overlaps, Choose strip rows shown in full; geometry tests at default scale and 1.75

**Wave 7** *(blocked on Wave 6 completion)*
- [x] 15-15-PLAN.md — Gap 1 (dialogs): Choose, first-run and New Collection checks on the background runner; parking helper removed; AST guard
- [x] 15-16-PLAN.md — Gaps 2 and 4: empty page by content (empty `.pretty` counts as empty, saved scan format 3); Destination follows a switch from the old folder or a blank box
**UI hint**: yes

### Phase 16: Repo Split

**Execution**: Interactive phase. Run with `/gsd-discuss-phase 16` and step-by-step execution, not `/gsd-autonomous`; the autonomous run stops after Phase 15.
**Goal**: The app code lives in a public tool repo that holds nothing private, and the owner's libraries live in a private collection repo with no code, while the owner's KiCad keeps working exactly as before
**Depends on**: Phase 15 (the app must run outside the repo before the code leaves it)
**Requirements**: SPLIT-01, SPLIT-02, SPLIT-03, SPLIT-04, SPLIT-05, SPLIT-06, SPLIT-07, SPLIT-08
**Success Criteria** (what must be TRUE):
  1. The tool repo holds the app code, tests, pyproject, planning and build scripts and no library content; the collection repo holds `Custom` and the third-party libraries and no code.
  2. The owner's KiCad keeps working after the split: every table URI resolves, with zero missing libraries before and after.
  3. The visibility of both GitHub repos is decided and set, and a pre-publish scan of the tool repo's full history finds no owner paths, vendor downloads, part data or other private or licence-restricted content.
  4. A fresh clone of the tool repo, without the collection, passes the test suite within a stated skip budget, with a synthetic sample in place of the TI vendor zip if that can't be published.
  5. The tool repo has a chosen licence, a README covering install and first run, the developer docs and the documented dev workflow (the tool runs against a chosen collection: the main checkout for KiCad, scratch collections for tests); the collection README covers naming, the atomic rule and the path variables.
**Open owner decisions** (from research SUMMARY.md):
  - D1 Split direction and history: keep this repo and its history as the public tool repo (collection a fresh `git init`), keep it as the private collection and build the tool repo from a filtered copy, or give the tool repo a fresh squashed history. The history holds 1,584 commits with `Co-Authored-By` / `Claude-Session` trailers and workstation paths.
  - D10 Licence for the tool repo (research placeholder: MIT), and how third-party share-alike content is treated.
  - D12 Whether the tracked `downloaded_examples/ul_CSD85301Q2.zip` (TI, Ultra Librarian) may be redistributed; if not, a synthetic builder replaces it first.
  - D13 Whether `.planning/` is published as is or scrubbed (workstation paths, part data).
  - D14 Repo visibility: `sylvanoMTL/kicad_libraries` and `sylvanoMTL/kicad_custom_library` are both public as of 2026-11-22. Make them private, or accept public and treat the split as stopping future exposure only.
**Research flags**: Interactive session first (D1, D10, D12, D13, D14). `git filter-repo` with gitlinks is unverified: rehearse on a throwaway clone and diff `git ls-tree -r HEAD`.
**Notes**: Rehearse on `git clone --no-local` copies first, with a `git bundle` and a `pre-split` tag; keep the library layouts and compare the resolved table URI list before and after (the 2026-10-21 incident). The live split runs from the main checkout KiCad reads (D-26). WurthElektronik stays a submodule in the collection until Phase 17. The tool repo gets Windows CI (`pytest -m "not slow"`); the legacy in-repo fallback is removed, the conftest live-collection guard is repointed and the library corpus becomes opt-in (`KICAD_TEST_CORPUS`). About 25 test modules read `Custom`, `WurthElektronik`, `downloaded_examples` or `.planning`; each is classified so the public suite can't go green by skipping. CLAUDE.md is split between the two repos. PITFALLS.md 8, 9, 10, 11, 12, 22.
**Plans**: 18/18 plans complete (13 code plans in waves 1-4, the rehearsal, 4 live-run plans; waves 6-9 are interactive)

Plans:
**Wave 1**
- [x] 16-01-PLAN.md — Tracer: synthetic Ultra Librarian zip (`tests/ulfixtures.py`) behind `zipfixtures.UL_ZIP` and `ul_package`; builder proven against all 31 Bucket A modules
- [x] 16-02-PLAN.md — `Source.LEGACY` removed: the code folder is never a library folder; User Guide and window default
- [x] 16-03-PLAN.md — `scripts/prepublish_scan.py`, `scripts/check_skip_budget.py`, Windows CI workflow; code-area findings cleared at the source
- [x] 16-05-PLAN.md — Collection side: `uri_diff.py` (D-22) and `cutover_collection.py` with the collection README, CLAUDE.md and .gitignore

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 16-04-PLAN.md — Tool-repo export: allow-list, scrub, `verify_export`, `build_tool_repo`, `sync_planning`; commit-msg and pre-push hooks (after 16-03: the hook runs its scan)
- [x] 16-06-PLAN.md — `corpus` and `needs_kicad` markers deselected with printed counts; `KICAD_TEST_CORPUS`, `KICAD_TEST_HIDE_KICAD`; guard on the corpus Custom/
- [x] 16-07-PLAN.md — Tool docs: MIT LICENSE, tool README (install, first run), tool CLAUDE.md with the dev workflow; `test_docs_split.py`
- [x] 16-17-PLAN.md — Seven Bucket A modules repointed at `UL_ZIP` (adapter, gate, generated-text, round-trip, KiCad-file, edits); pinned-hash test deleted
- [x] 16-18-PLAN.md — Seven Bucket A modules repointed at `UL_ZIP` (import window, install, suggestion, SnapEDA); vendor-sample skip deleted

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 16-08-PLAN.md — D-18 classification; live Custom / Wurth readers on the corpus
- [x] 16-09-PLAN.md — Real vendor downloads on the corpus; UL builder checked against the real sample; stay-local test and zip exception gone
- [x] 16-10-PLAN.md — `needs_kicad` on the twelve stock-library tests

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 16-11-PLAN.md — Static corpus audit; fresh-clone proof of the skip budget with and without KiCad; corpus run; tests/README.md; kept planning files scan clean

**Wave 5** *(blocked on Wave 4 completion; interactive)*
- [x] 16-12-PLAN.md — Rehearsal on `--no-local` copies: build, scan, fresh-clone tests, scratch remove-code commit, URI diff, corpus run

**Wave 6** *(interactive; this session, every git command on the main checkout)*
- [x] 16-13-PLAN.md — Live 1: preflight, owner go, bundles, both repos private, merge into main, push main / v2.0 / pre-split, stray branches deleted

**Wave 7** *(interactive)*
- [x] 16-14-PLAN.md — Live 2: build from pre-split, scan, owner approval, private `kicad-lib-manager`, CI, tool checkout with its own env and local setup, handoff

**Wave 8** *(interactive; new session in the tool checkout after the handoff sync)*
- [x] 16-15-PLAN.md — Live 3: remove-code commit in the main checkout, URI diff identical with zero missing, push, smoke start, old venvs

**Wave 9** *(interactive; tool checkout session)*
- [x] 16-16-PLAN.md — Live 4: read-only retirement inventory and final scan of GitHub's copy, owner approves what the retirement removes, worktree retired and memory moved as approved, owner flips the tool repo public
**UI hint**: no

### Phase 17: Library Catalog

**Goal**: The user can add, update and remove third-party KiCad libraries from GitHub inside the app, from a curated list or by URL, and WurthElektronik is managed this way in the owner's collection
**Depends on**: Phase 15 (collection root and manifest location), Phase 16 (WurthElektronik leaves the collection repo only after the tool repo no longer carries it)
**Requirements**: CAT-01, CAT-02, CAT-03, CAT-04, CAT-05, CAT-06, CAT-07, CAT-08, CAT-09, CAT-10, CAT-11, CAT-12
**Success Criteria** (what must be TRUE):
  1. The Library Catalog lists curated libraries with their status (not installed / installed / update available / problem), licence and size. A curated library is added in one click, with the licence shown before cloning and a shallow clone with progress and Cancel, validated before it is registered; it is recorded as a plain clone in the collection's manifest (URL, branch, commit, path variables), never a submodule, and appears in the scan and in Generate Tables.
  2. Add by GitHub URL installs a KiCad library and refuses non-KiCad, KiCad 5-only, PCM-only and private repos with a message saying why; every Add warns about nickname collisions with KiCad stock, other catalog or `Atomic_` libraries and never renames automatically.
  3. User can update an installed library, and remove one (clone and manifest entry) after a confirmation naming what goes. At startup a background check compares each installed library's remote and local commit without downloading, flags "Update available", never blocks, and shows the status as unknown with no error when offline.
  4. The path variables a library needs (for example `WE_3DMODEL_DIR`) are set through the old -> new confirmation, so its 3D models resolve; libraries on KiCad's add-on list are installed, updated and removed the KiCad way, in KiCad's `3rdparty` folder and recorded in `installed_packages.json`, so KiCad's manager sees one copy, and plugins, themes and add-ons from other repositories are never touched (D-38 to D-45); network git runs only in a separate runner (https only, no hooks or credential prompts, no submodule recursion, long paths on, autocrlf off), and the commit path cannot reach the network.
  5. Würth works end to end and forms the curated list; KiCad's reviewed libraries (such as 4ms, Alternate-KiCad-Library and SparkFun) are listed from KiCad's official add-on list, whose review counts as their verification, and are installed, updated and removed in KiCad's own add-on folder, where KiCad's manager sees them (D-38), and Espressif is rejected from the curated list with its reason (D-33, D-37); in the owner's collection WurthElektronik is a catalog entry with no missing library or 3D model afterwards.
**Research flags**: Decide at plan time: D2 (clone location and Würth path: `ThirdParty/<id>/` with a one-time rewrite of about 89 `WurthElektronik/...` URIs, or `<Vendor>/<Repo>` with Würth kept in place; `source_of` handles both), D6 (minimum git: 2.49.1+ for CVE-2025-48384 with a warning below; this machine has 2.49.0), D7 (update by `fetch --depth 1 origin <ref>` + `reset --hard FETCH_HEAD` on a clean tree, recommended, or `merge --ff-only`), D11 (curated list and licence gate: refuse libraries with no licence, or warn and ask for acknowledgement; research leans to the latter). Research: Git LFS pointer detection during staging (`version https://git-lfs`) and the GitHub 304 / ETag cost of the startup check (60 requests per hour unauthenticated). Unverified: Git Credential Manager versus `GIT_TERMINAL_PROMPT=0` (test with a private URL, also set `GCM_INTERACTIVE=Never`); the 3D model paths of Espressif, 4ms and Alternate-KiCad-Library.
**Notes**: Build order from research: (a) `catalog/gitnet.py` plus a `gitops.launch()` extraction, a layering test that commit-path modules cannot import gitnet, and a threat-model note; (b) manifest, curated list, `scan_source`, `sync_kicad_path_vars(extra_vars=...)`; (c) add / update / remove as plan, preview, apply, tested against local bare repos through `file://` (no network in tests); (d) catalog dialog with progress, Cancel and licence display; (e) the Würth conversion. Catalog Add and Remove change only the collection and its manifest; tables are written by Generate Tables (project-local from Phase 18). The update check runs automatically at startup (owner, 2026-11-22). The Würth conversion is a previewed transaction from the main checkout with a rollback tag: clone, verify the library set, define `WE_3DMODEL_DIR` (7,612 footprint model paths use it), Generate, rescan with zero missing, then remove the submodule (`deinit -f`, `git rm`, delete `.git/modules/...`). PITFALLS.md 6, 15-22.
**Plans**: 39/39 plans complete in 29 waves, the last being 17-39 (gap closure of the 17-38 owner findings) in wave 29: 27/27 executed in waves 1-19 (23 code plans, 3 owner checkpoints, 1 curated-list update), and 11 added on 2026-11-30 in waves 20-28 for D-38 to D-49 (KiCad-list libraries the KiCad way: 10 code and docs plans, 1 owner checkpoint); executors run sequentially on main this run. Plans 17-21 to 17-27 were inserted after the 17-17 owner check (its findings 1-6 and 8, decisions D-33 to D-37) and run before 17-18

Plans:
**Wave 1**
- [x] 17-01-PLAN.md — Tracer: a `file://` library through `procs.StreamedProcess`, hardened `catalog/gitnet`, staging, `ThirdParty/<id>`, `catalog.json`, the scan and the table URIs
- [x] 17-02-PLAN.md — Folded todo: the migration window stops its draft and rebuild timers on close

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 17-03-PLAN.md — Full gitnet surface, git version policy (refuse below 2.32, warn below 2.49.1), clone config allow-list, layering rules cutting the commit path off the network
- [x] 17-04-PLAN.md — URL and id rules, validated `catalog.json`, curated list (Würth, SparkFun) with 4ms / Alternate-KiCad-Library / Espressif as candidates, licence labels

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 17-05-PLAN.md — Scanner: `${VAR}` 3D model rule, `.staging` prune, `scan_source` / `remove_source`, `extra_vars`, catalog-aware table descriptions

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 17-06-PLAN.md — Staging check: refusals (not KiCad, KiCad 5 only, PCM only, LFS, links), collisions, path-variable detection, unresolved models

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 17-07-PLAN.md — The GitHub lookup, `fsutil.remove_tree`, Add and Reinstall as plan, stage and register (disk space, licence tick, `.gitignore` line)
- [x] 17-08-PLAN.md — Würth-specific code and tests follow `ThirdParty/<id>`; vendor-name invariant test
- [x] 17-09-PLAN.md — `scripts/catalog/wurth_to_catalog.py`: dry run and apply, the three D-26 pass checks, bundle and tag, module data moved, way back

**Wave 6** *(blocked on Wave 5 completion)*
- [x] 17-10-PLAN.md — Update and Remove, statuses, `check_updates`, slow real-git lifecycle proofs

**Wave 7** *(blocked on Wave 6 completion)*
- [x] 17-11-PLAN.md — Catalog window, browse slice: shell, notice strips, list, search, Details page, Check for Updates

**Wave 8** *(blocked on Wave 7 completion)*
- [x] 17-12-PLAN.md — Main window: File > Library Catalog... (Ctrl+Shift+L) with update count, startup check, busy rules, path-variable wiring
- [x] 17-13-PLAN.md — Add, Add by URL and Reinstall pages and jobs; job strip with Cancel; close question

**Wave 9** *(blocked on Wave 8 completion)*
- [x] 17-14-PLAN.md — After a job: source rescan, preselection, Würth selection carry-over (D-28), path-variable question
- [x] 17-15-PLAN.md — Update preview, dirty refusal, Remove confirmation, Set Path Variables...

**Wave 10** *(blocked on Wave 9 completion)*
- [x] 17-16-PLAN.md — User Guide page, shortcut row, CLAUDE.md, README, tests/README slow-module list

**Wave 11** *(owner checkpoint, real network)*
- [x] 17-17-PLAN.md — D-22 real-network checks (SparkFun, 4ms, Alternate-KiCad-Library, Espressif), Cancel, offline start, a real update

**Wave 12** *(blocked on Wave 11)*
- [x] 17-21-PLAN.md — Catalog window fixes from 17-17: file count while a download is checked, size on disk in the list, Remove page counts by kind, one name for a library added by address (`catalog/names.py`)

**Wave 13** *(blocked on Wave 12 completion)*
- [x] 17-22-PLAN.md — D-33 reader: KiCad's add-on list (`catalog/addons.py`), cache-aware and hardened, listings with not-addable reasons, KiCad's licence names, fixture and no-network guard
- [x] 17-23-PLAN.md — Main window fixes from 17-17: refreshing state with a spinning wheel and file count over the trees, one log line per catalog library, catalog names in the trees

**Wave 14** *(blocked on Wave 13 completion)*
- [x] 17-24-PLAN.md — D-33/D-34 names: KiCad's add-on names (`PCM_`) decided from a library's own links, recorded in `catalog.json`, applied by every scan; KiCad's own add-on manager left alone

**Wave 15** *(blocked on Wave 14 completion)*
- [x] 17-25-PLAN.md — D-33/D-36 window: KiCad's add-on list in the catalog (rows, Cannot be added yet, Listed in, Add from the list, licence from the list, Names in KiCad; offline the last kept copy with its date)
- [x] 17-27-PLAN.md — D-35 scratch switch for owner checks: `--scratch-root` / `KICAD_LIBMGR_SCRATCH_ROOT` move the app's settings, saved scans, backups and KiCad's settings folder under one folder

**Wave 16** *(blocked on Wave 15 completion)*
- [x] 17-26-PLAN.md — UI-SPEC, User Guide, CLAUDE.md and README for plans 17-21 to 17-25 and the scratch switch

**Wave 17** *(blocked on Wave 16 completion)*
- [x] 17-18-PLAN.md — Curated list after 17-17 and D-33: Würth and SparkFun stay, 4ms and Alternate-KiCad-Library come from KiCad's list, Espressif recorded in REJECTED

**Wave 18** *(owner checkpoint)*
- [x] 17-19-PLAN.md — Owner check of KiCad's add-on list with 4ms (D-37), then the Würth conversion rehearsal on a `--no-local` copy, all with `--scratch-root`

**Wave 19** *(owner checkpoint, live run)*
- [x] 17-20-PLAN.md — Live Würth conversion from the main checkout (real settings; the scratch switch stays off)

*KiCad-list libraries the KiCad way (D-38 to D-49, decided 2026-11-30 after the 17-20 live run):*

**Wave 20**
- [x] 17-28-PLAN.md — Tracer: a listed library zip installed into an isolated add-on folder, recorded in `installed_packages.json` in KiCad's format, shown as Installed; `catalog/kicad_pcm.py` (newest KiCad, `KICAD<n>_3RD_PARTY` and Documents, scratch and test isolation, the safe record)

**Wave 21** *(blocked on Wave 20 completion)*
- [x] 17-29-PLAN.md — D-44: SparkFun leaves the curated list, with the test migration to a sample curated entry first
- [x] 17-30-PLAN.md — Checked download and unpack: `catalog/pcm_download.py` (SHA-256, safe hosts, caps, Cancel) and `catalog/pcm_zip.py` (zip rules, library packages only)
- [x] 17-31-PLAN.md — Main window: the read-only "KiCad add-ons" group with its link and `${KICAD<n>_3RD_PARTY}` 3D checks (D-41)

**Wave 22** *(blocked on Wave 21 completion)*
- [x] 17-32-PLAN.md — KiCad's list as installable packages and statuses from KiCad's record: versions, KiCad's version rules, Installed in KiCad, Problem: second copy (services)

**Wave 23** *(blocked on Wave 22 completion)*
- [x] 17-33-PLAN.md — `catalog/pcm_ops.py`: install, reinstall, update and remove with KiCad closed, backup, rollback and no table rows

**Wave 24** *(blocked on Wave 23 completion)*
- [x] 17-34-PLAN.md — Catalog window: Add the KiCad way (licence page, download, package preview, Add Library), rows from KiCad's record

**Wave 25** *(blocked on Wave 24 completion)*
- [x] 17-35-PLAN.md — Catalog window: Details and buttons of every KiCad-way state, second copy, Add by URL pointer to the row

**Wave 26** *(blocked on Wave 25 completion)*
- [x] 17-36-PLAN.md — Update and Remove the KiCad way, the main window follow-up and the startup check of KiCad's list

**Wave 27** *(blocked on Wave 26 completion)*
- [x] 17-37-PLAN.md — User Guide, CLAUDE.md, README and UI-SPEC for D-38 to D-49

**Wave 28** *(owner checkpoint)*
- [x] 17-38-PLAN.md — D-45 owner check: gate, rehearsal with `--scratch-root`, then the live run with KiCad closed

**Wave 29** *(gap closure, blocked on Wave 28 completion)*
- [x] 17-39-PLAN.md — Catalog layout and wording fixes from the 17-38 owner check (findings 1-12): fixed bottom bar with one message area on every page, compact rows, package preview layout, no hold after a KiCad-way job, empty staging folder dropped, Folders gone, typed Destination kept through Rescan
**UI hint**: yes

### Phase 18: Project-Local Table Model

**Goal**: Generate Tables writes the library tables into the KiCad project the user picked, never into KiCad's global tables, and the user can see which project and which table model apply
**Depends on**: Phase 17 (catalog Add and Remove and Generate must agree on what a project's table lists)
**Requirements**: TBL-03, TBL-04, TBL-05, TBL-06, TBL-07
**Success Criteria** (what must be TRUE):
  1. Generate Tables writes `sym-lib-table` and `fp-lib-table` into the KiCad project folder chosen as Destination, and KiCad's global tables are unchanged afterwards.
  2. The Destination shows which KiCad project it is, warns when the folder has no `.kicad_pro`, and keeps recent project folders.
  3. After a library is removed from the collection, the next Generate drops it from the project's tables and the log names it.
  4. Generate states the table model (project-local, never global) and the User Guide explains it; when KiCad's global tables also list a managed library, the app warns that the project table shadows it.
**Research flags**: D5 was decided by the owner on 2026-11-22: project-local tables only. Research had recommended a global default, so its deliverables built on global tables (such as a Destination defaulting to KiCad's config folder) no longer apply. Verify on KiCad 10 that a project table takes precedence over the global one and how `.lck` files behave (MEDIUM confidence).
**Notes**: A `table_generator.remove_library_entries(dest, rel_prefix)` style removal covers TBL-05. Open for discuss-phase: what happens to the managed entries already in the owner's global tables (Generate never writes there; TBL-07 warns about them). PITFALLS.md 23, 24 (project tables shadow global ones by nickname).
**Plans**: 31/31 plans complete: 18-01..18-08 executed (7 code plans, then the gate and the owner check on a scratch KiCad project), 11 gap-closure plans 18-09..18-19 executed, 6 gap-closure plans 18-20..18-25 executed (second round, UI-SPEC amendment 2), 4 gap-closure plans 18-26..18-29 executed (third round, UI-SPEC amendment 3), 2 gap-closure plans 18-30..18-31 planned (fourth round: UI-SPEC amendment 4 A14 and the third code review's WR-01, IN-01..IN-04); executors run sequentially on main

Plans:
**Wave 1**
- [x] 18-01-PLAN.md — Tracer: Generate writes the picked project's lists through the one shared check (kicad_project.py), refuses KiCad's global folder, judges KiCad's lock (D-05)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 18-02-PLAN.md — Install Part on the shared check, the writer guard against KiCad's settings folder, the layering entry, docs for the refusals

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 18-03-PLAN.md — The Generate report: removed rows by reason (TBL-05), split warning, shadowing line over every KiCad version's global lists (TBL-07), migration outcome, User Guide section

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 18-04-PLAN.md — The KiCad project box: Name (folder), Browse on .kicad_pro, recent projects, the start, Generate waits for a project, no follow on a switch

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 18-05-PLAN.md — Project line and model line under the toolbar; ticks read back per project with the Atomic_ default and the split warning

**Wave 6** *(blocked on Wave 5 completion)*
- [x] 18-06-PLAN.md — Install Part's shadowing line and recent-list entry, the write-path invariant test; Pin wording; Restore Backup note in KiCad's global folder

**Wave 7** *(blocked on Wave 6 completion)*
- [x] 18-07-PLAN.md — Migration Result view on the project; long-text backstop

**Wave 8** *(blocked on Wave 7 completion)*
- [x] 18-08-PLAN.md — Gate (full run, skip budget, pre-publish scan of tree and history) and the owner check on a scratch KiCad project

**Cross-cutting constraints:** <!-- gsd:generated -->
- KiCad's real global sym-lib-table and fp-lib-table are byte-identical to the copy taken before (Get-FileHash and fc.exe /b)

Gap closure (from 18-VERIFICATION.md, 18-REVIEW.md and the owner check of 18-08; UI-SPEC amendment A1..A6; gap waves 1-11, one plan per wave):
- [x] 18-09-PLAN.md — Tracer: Generate never writes a project with another project's ticks (CR-01), a pending tick read ends with every scan (WR-01), a typed missing .kicad_pro is MISSING (IN-05)
- [x] 18-10-PLAN.md — Generate and Ctrl+G greyed out for an unusable folder and while checking, reason as tooltip (A2, owner 6b)
- [x] 18-11-PLAN.md — Box handlers: no "Existing ... found" lines, no GUI-thread disk access, live off-thread recent list, only projects remembered (A3, 6a, WR-02, WR-03, IN-01, IN-03)
- [x] 18-12-PLAN.md — Layout: Library collection and KiCad project boxes, no Change Folder button, source sentence, Select All by Symbols, line A under the box (A1, owner 6c)
- [x] 18-13-PLAN.md — Dialog machinery: widgets/notify.py, done-with-warning switch, test recorder and guard, rule texts (A4)
- [x] 18-14-PLAN.md — Generate Tables dialogs from the main, catalog and migration windows (A4, A6)
- [x] 18-15-PLAN.md — Dialogs for the folder switch, Explorer, Restore Backup, drops, busy refusals and user scans (A4)
- [x] 18-16-PLAN.md — Pin needs a real project (IN-04); dialogs for Pin, path variables and the catalog follow-up (A4)
- [x] 18-17-PLAN.md — Dialogs inside the import, migration and catalog windows (A4)
- [x] 18-18-PLAN.md — Install Part checks the project only when it writes (WR-04), Install Part dialog, dead table wrappers removed (IN-02)
- [x] 18-19-PLAN.md — Gate (full run, skip budget, scan of tree and history) and a short owner look at the layout and the dialogs

Gap closure, second round (from the 18-VERIFICATION.md re-verification, the 18-REVIEW.md re-review and the 18-19 owner look; UI-SPEC amendment 2, A7..A10; gap waves 1-6, one plan per wave):
- [x] 18-20-PLAN.md — Tracer: Import Part... on the Custom row, Rescan at the Symbols heading, the Library collection box without a button row (A7)
- [x] 18-21-PLAN.md — Ticks locked while the box holds no project, Select All and Deselect All greyed with the A10 tooltip (A8, A10)
- [x] 18-22-PLAN.md — Path-variable question and dialog over the window the step started from, quiet until it asks (WR-02, WR-03); no modal box inside a drop (WR-01); outcome boxes deleted (IN-04)
- [x] 18-23-PLAN.md — Catalog: a licence page that opens with a refusal and a failed discard each show one dialog (A9b, WR-04)
- [x] 18-24-PLAN.md — KiCad-open check reads the process list once more under a busy cursor (A9a); start log sentence (A9c); User Guide space (IN-01); tick source reset on a switch (IN-02); distinct box labels (IN-03)
- [x] 18-25-PLAN.md — Gate (full run, skip budget, scan of tree and history) and a short owner look at A7, A8 and A9a

Gap closure, third round (from the 18-VERIFICATION.md re-verification after the 18-25 owner look; UI-SPEC amendment 3, A11..A13; gap waves 1-4, one plan per wave):
- [x] 18-26-PLAN.md — Tracer: the KiCad-open check reads the program names with the Windows Toolhelp snapshot, tasklist with its retry only as the fallback, None on a failed listing (A13)
- [x] 18-27-PLAN.md — Action bar between the KiCad project box and the trees: green + Import Part into Custom... on the left, Rescan on the right; the Custom row, heading and empty-page buttons removed (A11)
- [x] 18-28-PLAN.md — Locked tick boxes drawn greyed by a tick-column delegate, names and status readable (A12)
- [x] 18-29-PLAN.md — Gate (full run, skip budget, scan of tree and history) and a short owner look at A11, A12 and A13

Gap closure, fourth round (from the 18-29 owner look, UI-SPEC amendment 4 A14, and the third code review 18-REVIEW.md WR-01, IN-01..IN-04; gap waves 1-2, one plan per wave):
- [x] 18-30-PLAN.md — Tracer: Rescan right after the green Import button at the same height, nothing at the right end of the bar (A14); the path-variable step never parents a box on a deleted window and always ends (WR-01); plan.refusals read directly, Source values, kicad_process docstring, the two Import Part actions (IN-01..IN-04)
- [x] 18-31-PLAN.md — Gate (full run, skip budget, scan of tree and history) and the owner's one-picture look at A14
**UI hint**: yes

### Phase 19: Menu Regroup

**Goal**: The menus are grouped by what they act on, File / Libraries / KiCad / Settings / Help, with every v3.0 action in its agreed place and every shortcut unchanged
**Depends on**: Phase 15, Phase 17, Phase 18 (every new action exists, so each is placed once)
**Requirements**: MENU-01, MENU-02, MENU-03
**Success Criteria** (what must be TRUE):
  1. The menu bar reads File / Libraries / KiCad / Settings / Help (layout of 2026-11-13, amended by the owner's Settings menu of 2026-12-02 and the 2026-12-04 answers, 19-CONTEXT D-01..D-06): File = Import Part, Exit; Libraries = Rescan Libraries, Select All / Deselect All, Check Atomic Parts, Migrate to Atomic Libraries, Library Catalog; KiCad = Generate Tables, Restore Backup; Settings = the Library Folder submenu, Set KiCad Footprint Path, KiCad Path Variables..., Pin Atomic Libraries in KiCad (a tick when every Atomic_ library is pinned, a click on the ticked item unpins, D-12); Help unchanged.
  2. Open / New Library Collection..., Use KiCad's Folder, Recent Library Collections and Show Library Folder in Explorer sit in Settings > Library Folder, and Library Catalog in Libraries.
  3. Every shortcut works as before (Ctrl+I, Ctrl+G, Ctrl+R, Ctrl+K, Ctrl+Shift+M, Ctrl+Shift+K, Ctrl+Shift+A, Ctrl+Shift+R, Ctrl+Shift+L, Ctrl+Q, F1), checked by a test that enumerates the menu actions against the CLAUDE.md shortcut table.
  4. The User Guide and CLAUDE.md name the new menu paths, and the User Guide still reopens on the section last chosen.
**Research flags**: Standard. Keep the User Guide section keys stable (the saved last section is keyed by name); PITFALLS.md 32.
**Notes**: Former backlog 999.1 (Phase 13 UAT Test 4). Layout with separators as decided: Libraries = Rescan Libraries (Ctrl+Shift+R), Select All / Deselect All, separator, Check Atomic Parts (Ctrl+Shift+A), Migrate to Atomic Libraries (Ctrl+Shift+M); KiCad = Generate Tables (Ctrl+G), Restore Backup (Ctrl+R), separator, Pin Atomic Libraries in KiCad (Ctrl+Shift+K), Set KiCad Footprint Path (Ctrl+K). The menu is named Libraries because Rescan and Select All also cover Würth; Pin lives under KiCad because it edits KiCad config. Phases 15 and 17 add their actions to the existing menus; this phase moves the existing QAction objects. ROOT-03 and ROOT-11 already put Choose library folder... and the recent folders under File; the place of Open in Explorer and Library Catalog is confirmed at discuss time.
**Plans**: 10/10 plans complete

Plans:
**Wave 1**
- [x] 19-01-PLAN.md — Tracer: plain refusal sentences of the path-variable step (Pin keeps its own), the read-only rows helper, the catalog-name helper
- [x] 19-02-PLAN.md — Tracer: the Now / After PathVarsDialog (Question and Already-right variants) and the conftest guard on its exec

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 19-03-PLAN.md — Tracer: File / Libraries / KiCad / Settings / Help with the moved QActions, Select All / Deselect All, KiCad Path Variables..., the Library Folder submenu and the menu-walking tests

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 19-04-PLAN.md — Tracer: every path-variable caller shows the dialog through one seam; the test fixtures move to the shared seam helper

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 19-05-PLAN.md — Tracer: the on-demand item's Already-right and plain Error variants, every caller reaches the same dialog, the real dialog leaves the guide usable

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 19-06-PLAN.md — Tracer: the User Guide names the new menu paths and the dialog, section keys pinned first
- [x] 19-07-PLAN.md — Tracer: CLAUDE.md Menu Bar and Menu Shortcuts checked against the app; README, in-app sentences and templates

**Wave 6** *(blocked on Wave 5 completion)*
- [x] 19-08-PLAN.md — Tracer: full gate, then the owner's look at pictures of the menus and the dialog (blocking checkpoint)

**Gap closure G-01** *(owner picture check of 19-08, D-12, UI-SPEC Amendment 2; gap waves)*
- [x] 19-09-PLAN.md — Tracer: Pin Atomic Libraries in KiCad... carries a tick; a click on the ticked item unpins only the Atomic_ pins through the Pin step's gates, question, backup and write; CLAUDE.md and the User Guide say so (gap wave 1)
- [x] 19-10-PLAN.md — Tracer: full gate, then the owner's look at two pictures: the ticked item and the Unpin question (blocking checkpoint; gap wave 2)
**UI hint**: yes

### Phase 20: Python 3.14 Minimum

**Goal**: Python 3.14 is the one declared minimum everywhere, and a user on an older Python gets a clear message instead of a traceback
**Depends on**: Phase 16 (the tool repo's `pyproject.toml` and README)
**Requirements**: PY-01, PY-02, PY-03
**Success Criteria** (what must be TRUE):
  1. `pyproject.toml` declares `requires-python >=3.14` with the dependencies and dev groups, and the README states the minimum.
  2. PROJECT.md and CLAUDE.md constraints say Python 3.14, and a test fails if they disagree with `pyproject.toml`.
  3. The Python 3.10 compatibility check is gone, and the undefined-name check that replaces it still fails on a G-13-1-a kind of bug (a NameError hidden by 3.14's deferred annotations).
  4. Starting the app on an older Python shows a clear message naming the required version, not a traceback.
**Research flags**: Standard. The undefined-name check can be ruff F821 or `tests/test_annotations_resolve.py` rewritten with `annotationlib`.
**Notes**: Research suggests deleting the main checkout's old `env-py311` venv and noting it. The version guard sits in the app's entry point. PITFALLS.md 31.
**Plans**: 5/5 plans complete

Plans:
**Wave 1**
- [x] 20-01-PLAN.md — Tracer: the old-Python guard (`_pyversion.py`, called first in the entry's `main()`): one plain line, a Windows box, exit code 1; old-syntax and import-isolation tests; the conftest guard against a real box

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 20-02-PLAN.md — Tracer: the undefined-name gate rewritten with annotationlib's VALUE format, a throwaway-module meta-test, the 3.10 grammar check gone

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 20-03-PLAN.md — Tracer: the 3.10-3.13 branches go (rmtree onexc only, Severity as StrEnum byte-for-byte, the 3.11-syntax regex test and the dead codec skip)

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 20-04-PLAN.md — Tracer: pyproject `[project]` with `requires-python >=3.14` and `[dependency-groups] dev`; README, CLAUDE.md, PROJECT.md and the User Guide say 3.14; agreement tests

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 20-05-PLAN.md — Tracer: full gate, the guard on a real older CPython without a box, then the owner's one-step look at the line and the box (blocking checkpoint)
**UI hint**: no

### Phase 21: Windows Installer and Release

**Goal**: Anyone on Windows can install the app from a GitHub release with a per-user installer, and the installed app behaves like the source app
**Depends on**: Phase 20 (the declared minimum and the frozen interpreter agree)
**Requirements**: PKG-01, PKG-02, PKG-03, PKG-04, PKG-05, PKG-06, PKG-07
**Success Criteria** (what must be TRUE):
  1. One local command builds the frozen app (Nuitka standalone) and the NSIS installer, and pushing a `v*` tag builds the installer in GitHub Actions and attaches it to the release with its SHA-256.
  2. The installer installs per user with a Start menu shortcut and an uninstaller, upgrades in place, and never deletes settings or the library collection.
  3. On a machine without Git for Windows, the installer explains, links the download and lets the user continue, and the app checks for Git again at startup.
  4. The installed app behaves like the source app: the saved scan is reused, no console window flashes for git or kicad-cli, the User Guide opens and an import runs.
  5. The app says when a newer GitHub release exists (it never installs it), and About shows the Qt/PySide6 LGPL notices that ship with the app.
**Research flags**: Freeze-tool spike before planning: PyInstaller 6.22.3 onedir (measured in research: 66 s build, 123 MB, 38 MB compressed, started offscreen) against Nuitka 4.3.5 (84 MB, about 5 minutes cold) on Python 3.14.4 and PySide6 6.12, comparing size, start time and Defender on a clean VM; Nuitka only if PyInstaller fails (D8). A PySide6-Essentials-only build is not yet tested against the full suite. Signing was decided by the owner on 2026-11-22: none, ship unsigned and document the SmartScreen warning (D15; SignPath stays FUT-02). Unverified: the frozen saved scan (`_code_signature()` returns "" without `.py` files; use the version plus a build stamp and assert a non-empty signature), the installer's running-app check (mutex or FindWindow), antivirus and SmartScreen behaviour (clean-VM Defender and VirusTotal in the release checklist).
**Notes**: From research: a `_version.py` single source; `main()` moved into `kicad_lib_manager/app.py` with the root script a shim; the freeze tool is Nuitka standalone with its options in a committed `packaging/nuitka-options.txt` (PySide6-Essentials, licence files as data; D-06 changed by the owner on 2026-12-05, replacing the earlier PyInstaller spec); a `--selftest` frozen smoke test (offscreen start, scan a tiny collection, exit 0); an NSIS 3.13 script (per-user under `$LOCALAPPDATA\Programs`, `RequestExecutionLevel user`, advisory Git check via PATH, HKCU and HKLM InstallPath and Program Files, no bundled Git; the uninstaller removes the program folder only and asks, default No, before settings); `release.yml` on `v*` tags. Child processes go through Phase 15's `run_process()` helper. PITFALLS.md 25-30.
**Plans**: 14/15 plans executed

Plans:
**Wave 1**
- [x] 21-01-PLAN.md — Tracer: `_version.py`, About with version, tool repository, MIT and the Qt LGPL line, the Licences window and the shipped notice files; the name KiCad Library Manager (D-01, D-02)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 21-02-PLAN.md — The entry strips the bundle from PATH, creates the running-app mutex and dispatches `--selftest` (one offscreen pass on a scratch collection)

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 21-03-PLAN.md — The frozen saved-scan signature from the build-time hash; the full selftest (reuse, icon, guide, Git, modules, marker); frozen APP_DIR

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 21-04-PLAN.md — The D-04 Git start line (one amber line, no dialog) and `find_git`'s registry and Program Files fallback

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 21-05-PLAN.md — The release check (D-03): the GitHub lookup, the info line and the hidden Help item `Download Version X.Y.Z...`

**Wave 6** *(blocked on Wave 5 completion)*
- [x] 21-06-PLAN.md — `scripts/build_installer.py` with fake-runner tests, `requirements-build.txt`, the committed spec, the ignored build output

**Wave 7** *(blocked on Wave 6 completion)*
- [x] 21-07-PLAN.md — The per-user NSIS installer and `detect.nsh` (compiled on a stand-in folder, never run) and their text tests

**Wave 8** *(blocked on Wave 7 completion)*
- [x] 21-08-PLAN.md — Nuitka (D-06 changed 2026-12-05) in the app: `"__compiled__" in globals()`, no PATH strip, APP_DIR without a frozen branch, the selftest's folder and notices checks, the Nuitka notice

**Wave 9** *(blocked on Wave 8 completion)*
- [x] 21-09-PLAN.md — The build for Nuitka: `packaging/nuitka-options.txt`, four hash-pinned build packages, the MSVC preflight, the hash-checked Dependency Walker download, stdin closed, the move to `dist/KiCadLibraryManager`

**Wave 10** *(blocked on Wave 9 completion)*
- [x] 21-10-PLAN.md — The installer for the flat folder: the generated uninstall list, upgrade through the installed uninstaller, the desktop shortcut kept (compiled, never run)

**Wave 11** *(blocked on Wave 10 completion)*
- [x] 21-11-PLAN.md — The owner confirms the four packages and the one download; the first real Nuitka build (installer compiled, not run)

**Wave 12** *(blocked on Wave 11 completion)*
- [x] 21-12-PLAN.md — `release.yml` (v* tags, dry run, least privilege, no clobber, no cache, 45 minutes) and the CI-only `scripts/check_installer.py`

**Wave 13** *(blocked on Wave 12 completion)*
- [x] 21-13-PLAN.md — README install route and Nuitka build, the release checklist with the D-05 hand test, the User Guide page, CLAUDE.md, PKG-01 wording

**Wave 14** *(blocked on Wave 13 completion)*
- [x] 21-14-PLAN.md — Gate: full suite, skip budget, scans, fresh build; the owner pushes and runs the dry run; the D-05 hand test

**Wave 15** *(blocked on Wave 14 completion)*
- [ ] 21-15-PLAN.md — Pre-flight and the owner's decision on publishing v3.0.0; read-back of the live release

**Cross-cutting constraints:** <!-- gsd:generated -->
- PKG-03 concurrency: The installer's Git page never blocks the install (Continue proceeds, Cancel installs nothing); the app's start-time Git check runs off the GUI thread and never delays the main window; Git installed while the app runs is noticed at the next start (no live watch); one warning line per start at most.
- PKG-06 boundary: Only a strictly newer stable release (not draft, not prerelease) produces the log line and the Help item; the same or an older version, a malformed tag, a non-200 answer, an oversized or non-JSON body, a timeout or no network produce nothing at all (no log line, no dialog); versions compare numerically part by part; the release page URL is built from the validated tag, never taken from the answer; the check runs once per start, off the GUI thread.
- PKG-02 boundary: The installed version decides: the same version re-installs in place without a question (repair), a newer installer upgrades in place, an older installer is refused with a plain message (no downgrade); versions are compared numerically part by part (3.10.0 is newer than 3.9.0), never as strings.
- PKG-04 state: The compiled saved-scan signature is never empty, is the same for two builds of the same source and changes when the scan code changes; no PATH folder inside the install folder holds a DLL a child process could load (the selftest's folder check); `--selftest` exits 0 on success and non-zero with one line on failure, uses only scratch folders and writes nothing to the user's real settings, KiCad config or collection.
- PKG-01 failure: The one build command stops with a non-zero exit code and one plain line naming the cause when a prerequisite is missing or wrong (no makensis found, Nuitka not finding MSVC 14.3, a build pin without its SHA-256 or different from what build-env holds, a bad `packaging/nuitka-options.txt`, a Dependency Walker download that fails or has another SHA-256, `_version.py` different from pyproject, Nuitka or makensis failing), and never leaves a file under the final installer name or a SHA-256 file from a failed run; a test with fake runners covers each refusal.
- PKG-05 failure: A `v*` tag whose version differs from `_version.py` fails the release job before any upload; branch pushes and other tags publish nothing; the SHA-256 file names the exact installer file name and its hash matches the uploaded bytes; a release that already exists for the tag is not overwritten (the job fails instead of clobbering).
- PKG-02 ordering: Upgrade and uninstall check the running-app marker (the named mutex) before any file is touched and stop with a plain message while the app runs; an upgrade first lets the installed version's own uninstaller remove its files, then writes the program files, and writes the registry version last, so an interrupted upgrade is repaired by running the installer again.

**UI hint**: no

## Progress

| Milestone | Phases | Plans | Tasks | Shipped |
|-----------|--------|-------|-------|---------|
| v1.0 Part Importer | 1-7 | 70 | 148 | 2026-10-25 |
| v2.0 Atomic Libraries | 8-13 | 111 | 228 | 2026-11-13 |

**Execution Order:**
Phases execute in numeric order: 14 → 15 → 16 → 17 → 18 → 19 → 20 → 21. Phases 14-15 run autonomously; Phase 16 is interactive.

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 14. Test Suite Speed-Up | v3.0 | 6/6 | Complete    | 2026-11-23 |
| 15. Choose Library Folder and New Collection | v3.0 | 16/16 | Complete    | 2026-11-23 |
| 16. Repo Split | v3.0 | 18/18 | Complete    | 2026-11-26 |
| 17. Library Catalog | v3.0 | 39/39 | Complete    | 2026-12-01 |
| 18. Project-Local Table Model | v3.0 | 31/31 | Complete    | 2026-12-04 |
| 19. Menu Regroup | v3.0 | 10/10 | Complete    | 2026-12-04 |
| 20. Python 3.14 Minimum | v3.0 | 5/5 | Complete    | 2026-12-05 |
| 21. Windows Installer and Release | v3.0 | 14/15 | In Progress | - |
| 22. Correcting Parts and Git | v3.0 | 32/32 | Complete    | 2026-12-10 |

## Backlog

Former backlog 999.1 is now VER-01 (Phase 8) and 999.2 is now VER-02 (Phase 12).
The later backlog 999.1 (Phase 13 UAT Test 4, menu regroup) is now MENU-01..MENU-03 (Phase 19).

### Phase 999.3: Follow-up — Phase 12 deferred UAT follow-up: Test 3 (BACKLOG)

**Goal:** Resolve the UAT checkpoint deferred during Phase 12 verification
**Source phase:** 12
**Deferred at:** 2026-11-11 during /gsd-verify-work 12 session completion
**Follow-ups:**
- [ ] Test 3: KiCad-open question before the path-variable change (REV-05): re-test after the merge from the main checkout (not a worktree), changing CUSTOM_3DMODEL_DIR, with KiCad open; check Retry / Change anyway / Not now and that KiCad's other settings are kept. (deferred 2026-11-11)

### Phase 999.4: Follow-up — Phase 12 deferred UAT follow-up: Test 4 (BACKLOG)

**Goal:** Resolve the UAT checkpoint deferred during Phase 12 verification
**Source phase:** 12
**Deferred at:** 2026-11-11 during /gsd-verify-work 12 session completion
**Follow-ups:**
- [ ] Test 4: Window stays live during a real kicad-cli rebuild (REV-04): Finishing strip, slow note and Cancel with a real rebuild; too fast to catch by hand, covered by automated tests. (deferred 2026-11-11)

### Phase 22: Correcting Parts and Git

**Goal:** A wrongly added part can be corrected inside the app, and the `Custom` repository can be handled without a terminal: a Git menu (Commit Changes... for every uncommitted file in `Custom`, also files left from earlier imports; Remote and Push/Pull; History; Git Name and Email), Import Part can replace a part that is already installed, and a part can be deleted from its library (its footprint and 3D model too when no other part uses them). Also the hand-test nits: count wording ("1 footprint library"), the "Custom branch: not available" line on a new collection, and a plain how-to in the "git does not know who you are" message.
**Origin:** the 21-14 hand test (2026-12-07). The owner decided it is built before the v3.0.0 release: plan 21-15 (the release) runs after this phase.
**Requirements**: GIT-01, GIT-02, GIT-03, GIT-04, PART-01, PART-02
**Depends on:** Phase 21 plans 21-01 to 21-14 (21-15, the release, depends on this phase)
**Plans:** 32/32 plans complete

Plans:
**Wave 1**
- [x] 22-01-PLAN.md — Tracer: no Git name and email gives one plain sentence and the branch of a new collection; the Commit-step texts of UI-SPEC 9b, the counting helper, the banned-word scan

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 22-02-PLAN.md — Tracer: the owner's forgotten parts read from `git status` and committed by part (Qt-free); ties, sorting and the generated message
- [x] 22-03-PLAN.md — Counts in the number's form: the scan line, the self check's pinned line, the catalog texts

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 22-04-PLAN.md — Tracer: the Git menu with Commit Changes... (`Ctrl+Shift+C`) commits the two forgotten parts; the shared commit host; the User Guide page Git
- [x] 22-05-PLAN.md — Who uses a footprint or 3D model, read from disk; a commit that deletes a used file is refused

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 22-06-PLAN.md — The Commit Changes window complete: reasons, ties, the live message, every state
- [x] 22-07-PLAN.md — Delete below the window: the `delete` step with backup and undo, what goes and what stays, the refusals

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 22-08-PLAN.md — The Commit Changes (n) button in the action bar and the one rule list of the Git menu
- [x] 22-09-PLAN.md — Replace below the window: overwrite, write beside, keep or remove files; the Replace commit

**Wave 6** *(blocked on Wave 5 completion)*
- [x] 22-10-PLAN.md — Git Name and Email...: for Custom by default, account-wide only with the tick; the guard for the machine's Git settings
- [x] 22-11-PLAN.md — Replace below the window: what differs, Keep mine, the refusals, the Removed rows of the preview

**Wave 7** *(blocked on Wave 6 completion)*
- [x] 22-12-PLAN.md — History...: the commits of Custom and their files, read-only

**Wave 8** *(blocked on Wave 7 completion)*
- [x] 22-13-PLAN.md — Remote...: link, change and remove by https address; no secret is stored or shown

**Wave 9** *(blocked on Wave 8 completion)*
- [x] 22-14-PLAN.md — Check Remote and Check Address with Git's own sign-in; the step window; the failure table

**Wave 10** *(blocked on Wave 9 completion)*
- [x] 22-15-PLAN.md — Push with its counts and every refusal in plain words; never forced

**Wave 11** *(blocked on Wave 10 completion)*
- [x] 22-16-PLAN.md — Pull when only the remote has news; Custom alone is read again

**Wave 12** *(blocked on Wave 11 completion)*
- [x] 22-17-PLAN.md — Pull when both sides changed: combine different files, refuse the same file, put everything back after a failure

**Wave 13** *(blocked on Wave 12 completion)*
- [x] 22-18-PLAN.md — Delete Part... from the tree and the Libraries menu, with the question and Keep Part as the safe answer

**Wave 14** *(blocked on Wave 13 completion)*
- [x] 22-19-PLAN.md — The Part Deleted window, the emptied library and Generate Tables, the docs of deleting

**Wave 15** *(blocked on Wave 14 completion)*
- [x] 22-20-PLAN.md — Replace the installed part in the import window: the box, Replace Part, the result, one surface for a failure

**Wave 16** *(blocked on Wave 15 completion)*
- [x] 22-21-PLAN.md — The replace box complete: what differs with Keep mine, removed and kept files, the docs of replacing

**Wave 17** *(blocked on Wave 16 completion)*
- [x] 22-22-PLAN.md — Checks across all new windows; README, CLAUDE.md, the collection templates, the release texts

**Wave 18** *(blocked on Wave 17 completion)*
- [x] 22-24-PLAN.md — User Guide pictures: every window with numbered controls and a matching table, made from the real widgets with made-up data

**Wave 19** *(blocked on Wave 18 completion)*
- [x] 22-25-PLAN.md — A committed part counts as committed with Git for Windows' default line ends; five small corrections of windows found by the pictures

**Wave 20** *(blocked on Wave 19 completion)*
- [x] 22-26-PLAN.md — The missing guide pictures (import form, preview and result, migration, catalog Add preview) and the ones that mislead

**Wave 21** *(blocked on Wave 20 completion)*
- [x] 22-27-PLAN.md — Review findings: no delete or replace takes a file a part needs; the commit after a correction works

**Wave 22** *(blocked on Wave 21 completion)*
- [x] 22-28-PLAN.md — Review findings: a Pull never touches what the user saved; true counts and answers of the Git menu

**Wave 23** *(blocked on Wave 22 completion)*
- [x] 22-29-PLAN.md — Review findings: the ticks are what is committed; one rule for a library that is being read

**Wave 24** *(blocked on Wave 23 completion)*
- [x] 22-30-PLAN.md — Second review: a Pull after a Pull that was cut off goes on; Pull can be pressed at any time

**Wave 25** *(blocked on Wave 24 completion)*
- [x] 22-31-PLAN.md — Undo This Commit in the History window, asked for after the first hand test (D-17)

**Wave 26** *(blocked on Wave 25 completion)*
- [x] 22-32-PLAN.md — Third review: no line-end setting blocks a step; every sentence of the undo helps

**Wave 27** *(blocked on Wave 26 completion)*
- [x] 22-23-PLAN.md — Gate: full suite, skip budget, scans, one local build; the owner checks the sign-in, Push, Pull, the forgotten parts, replace and delete (blocking checkpoint)
