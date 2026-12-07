# Phase 22: Correcting Parts and Git - Research

**Researched:** 2026-12-07
**Domain:** Qt-free git plumbing for an app-owned repository (`Custom/`), part-level change tracking of KiCad library files, text-level edits of `.kicad_sym` files, a transactional delete/replace of library files, and Windows credential-manager sign-in through Git itself.
**Confidence:** HIGH for everything read in this repository and everything proven by experiment (Git 2.56.1.windows.1, Git Credential Manager 2.9.1, local `file://` and loopback-HTTP scratch repositories); MEDIUM for GitHub/GCM behaviour taken from documentation; the one thing that cannot be proven without a real sign-in (GCM window under `CREATE_NO_WINDOW`) is isolated in the Assumptions Log and needs one owner hand test.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Commit Changes window**
- **D-01:** Commit Changes... lists what is not committed in `Custom` **by part**. There is one row per part added, changed or removed, with its library and its files under it. Each row has a tick. Files that belong to no part (README, .gitignore, .gitkeep and other starter files of a new collection) sit in their own ticked group. The user can commit only some parts.
- **D-02:** The atomic rule blocks the commit, as in the import's Commit step. A ticked part that fails is named with its reasons, and unticking it lets the others be committed. The existing commit gate is reused; no second rule.
- **D-03:** Besides the Git menu item, the action bar (beside Rescan) shows a **Commit Changes (n)** button, where n is the number of parts not committed. It is shown only when something in `Custom` is not committed, so a part skipped at import is never forgotten. It opens the same window.
- **D-04:** The proposed message is built from the ticked parts. The subject reads like `Add LM324N, MCP1703T-1202E_CB` or `Add 2 parts, remove 1`, followed by one line per part with its library. It is editable before Commit. Single-import messages keep today's format.

**Remote, Push and Pull**
- **D-05:** The remote is set up by **pasting its https address** in Git > Remote... (`origin` of `Custom`), with a link to GitHub's page for creating an empty repository. The window can also change or remove the remote. The app does not create repositories. — **Reversibility:** reversible
- **D-06:** Push and Pull use **Git's own sign-in**: Git for Windows' credential manager opens the browser once and remembers it. The app never asks for, sees, stores or logs a password or token, and strips credentials from any address it shows or logs.
- **D-07:** Pull takes **only clean updates**. It applies the remote's commits when yours can follow them simply (a fast-forward, or both sides changed different files with no overlap). When both sides changed the same file it changes nothing and says so in plain words; it never leaves a merge conflict inside KiCad files.
- **D-08:** Nothing goes on the network by itself. **Git > Check Remote** asks the remote, and the menu then shows `Push (2 commits)` / `Pull (1 commit)`. There is no check at start.

**Replace a part**
- **D-09:** When Import Part finds that the part is already installed, the window offers **Replace the installed part** instead of stopping with "Nothing to install: this part is already in ...". It shows the installed part next to the new one: the pins, footprint, 3D model and fields that differ. Install then replaces it.
- **D-10:** A replace changes the symbol, the footprint and the 3D model. When another part still uses the old footprint (or 3D model), that part keeps it and the new one is added beside it.
- **D-11:** An old footprint or 3D model that no part uses any more after the replace is **deleted in the same step**, and listed before the user confirms. Git keeps the old version in its history.
- **D-12:** Fields that differ are listed and the new package's values are used, unless the user ticks **keep mine** for a field (for example a Description corrected by hand in KiCad).

**Delete a part**
- **D-13:** Deleting starts from a right-click on the part in the Symbols tree > **Delete Part...**, and from a Libraries menu item for the selected part. It is offered for parts of `Custom` only, one part at a time.
- **D-14:** The question lists everything that goes: the symbol, and its footprint and 3D model when no other part uses them. Files another part still uses stay, and those parts are named. It also says that parts placed from this library in KiCad projects will show a missing symbol. **Keep Part** is the default button and the answer of Esc. — **Reversibility:** reversible (files are backed up first; git history keeps committed parts)
- **D-15:** Deleting the last part of a library deletes the empty library file too. The next Generate Tables drops its row from the project's library lists, as TBL-05 already does for a library that left the collection.
- **D-16:** The result of a delete or replace offers the same Commit step as an import (message `Remove LM324N from Atomic_Amplifier_Operational` / `Replace ...`). If it is skipped, the Commit Changes (n) button reminds the user.

### Claude's Discretion
- **Git menu placement and items:** a new top-level menu **Git** between Libraries and KiCad (it extends Phase 19's D-01 menu bar; the owner asked for a menu to control Git). Order: Commit Changes..., separator, Check Remote, Push, Pull, Remote..., separator, History..., Git Name and Email.... Pick a free shortcut for Commit Changes... only; every existing shortcut stays (MENU-03).
- **History...:** a read-only list of `Custom`'s commits (date, message, files of the selected commit). No checkout, revert or reset.
- **Git Name and Email...:** shows the name and email Git uses for `Custom`, and where they come from. It writes them for this `Custom` repository only by default, with an option to set them for all repositories of the Windows account. An existing global identity is never overwritten without that option.
- **Two parts in one library file:** a commit should contain exactly the ticked parts. When the changes of two parts cannot be separated in one `.kicad_sym` safely, they are ticked together and the window says why.
- **Parent repository:** the existing "Also commit the Custom ref in the parent repo" option applies in Commit Changes as in the import, with the same rules.
- **Safety:** replace and delete follow the project rules: preview first, the same transaction and backup approach as the importer, refusals while a scan runs or another window works on the collection, and the wrong-checkout rule (D-26).
- **Nits:**
  - counts in the number's form ("1 symbol library, 1 footprint library") in the main window, the catalog texts and the selftest's pinned line;
  - the branch line shows the branch of a new repository with no commit yet instead of "not available";
  - the "git does not know who you are" message names Git > Git Name and Email....

### Deferred Ideas (OUT OF SCOPE)
- The app creating the GitHub repository for the user (needs a GitHub sign-in inside the app).
- A background check at start for commits to push or pull.
- Deleting several selected parts in one step.
- Typing a token into the app.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| GIT-01 | Commit Changes... lists every uncommitted change of `Custom` by part (also files left from earlier imports), with a tick per part, an editable message built from the parts and the atomic check that blocks a failing part | B1-B3: status to part rows (`pending.py`), ties by library file, reuse of `CommitPlan` + `commit_gate` + `commit_step`; perf rule for the probe |
| GIT-02 | A Commit Changes (n) button in the action bar shows while something in `Custom` is not committed | B4: one status call plus parsing changed `.kicad_sym` files, run through `run_in_background` after scan end/commit/replace/delete/pull |
| GIT-03 | The user can set, change and remove the remote of `Custom` by its https address, check it on request, and Push and Pull with Git's own sign-in; Pull never leaves a conflict in a library file | A1-A6: new `gitsync.py` runner (user's credential config kept, askpass cleared, https only), failure classification, clean-update test, restore-on-failure, address validation |
| GIT-04 | The user can see the history of `Custom` and set the name and email Git signs commits with | E1-E3: `gitops.commit_log`, `gitconfig.py` identity read/write, isolation of the account-wide file |
| PART-01 | Importing a part that is already installed offers to replace it, with the differences shown, a keep-mine choice per field and unused old files removed | C1-C3: `importer/replace.py` wrapper around `build_plan`, existing override machinery for keep-mine, `delete` op in the install applier |
| PART-02 | A part of `Custom` can be deleted with a confirmation that names everything that goes; its footprint and 3D model go only when no other part uses them, and an emptied library goes too | D1-D4: text-edit deletion verified byte-exact, `importer/usage.py` users index (fresh from disk), shared transaction |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

Directives the plans must honour (`CLAUDE.md` wins over the partly outdated `.claude/CLAUDE.md`):

- Python 3.14 minimum, PySide6 6.12.0, stdlib only otherwise; Windows is primary; standard CPython (not MSYS2); interpreter for everything is `env/Scripts/python.exe`.
- Long work off the GUI thread; every refusal or failure of an action the user started shows **one** dialog through `MainWindow._notify` (`notify.show_outcome`) and one log line, except windows with their own message area (UI-SPEC section 10 one-surface rule). Tests read the `dialogs` recorder; a real modal box fails a test.
- Plain-language UI: no git jargon in user-facing text (UI-SPEC bans `HEAD`, `ref`, `work tree`, `origin`, `upstream`, `token`, `staged`, `fast-forward`, `merge`, `credential` as whole words; section 9b rewords the existing Commit-step texts).
- Writes are planned, shown and backed up before they happen; KiCad files are written atomically; hooks always run and `--no-verify` is never passed (`kicad_lib_manager/gitops.py:3-5` docstring: "Hooks always run and --no-verify is never passed (D-06)").
- Every existing shortcut stays (MENU-03); `Ctrl+Shift+C` is the only addition; `tests/test_menu_regroup.py` pins the menu layout, the shortcuts and the `CLAUDE.md` shortcut list.
- `CLAUDE.md` and `kicad_lib_manager/widgets/help_dialog.py` are CRLF files: edit with the Edit tool only.
- A test that creates a real git repository must carry `@pytest.mark.slow`; the catalog and commit tests never use the network (local `file://` repositories, fake runners); skip budget 10.
- Wrong-checkout rule (D-26): Pull (when it changes files), Replace and Delete Part end with the existing amber sentence naming both folders; Commit, Push, Remote, History and Name never mention it.
- The repository is public: nothing in code, tests, docs or planning files may name workstation paths, account names, e-mail addresses or the owner's private collection repository (the pre-push scan blocks it).
- GSD workflow: changes go through a GSD command; no `Claude-Session:` lines in commits.

## Summary

Every research question has a concrete, mostly verified answer. The phase is large but decomposes cleanly because the repository already contains the hard parts: a path-limited commit pipeline (`gitops.commit_paths`, `commit_step`, `commit_gate`, `CommitFile.deleted`), a hardened streaming process starter with process-tree kill (`procs.start_process`), a transactional file applier with rollback (`importer/applier.py`) and a second one that already deletes (`importer/migration/applier.py`), a byte-preserving S-expression editor (`sexpr.py` + `kicad_files.py`), and a fresh-from-disk "who links this footprint" scan (`planner._linking_symbols`). What is missing is (1) a way to turn `git status` into part rows, (2) a network runner that keeps the user's own sign-in, (3) a pull that cannot leave a conflict or a half-written tree, and (4) delete/replace plumbing.

Five findings change the UI contract or the obvious design and should be settled by the planner up front:

1. **Pull cannot honestly say "never commits for you".** Combining two sides that touched different files needs a merge commit; rebasing would rewrite local commits and can leave the parent repository recording a Custom commit that exists on no branch (the owner's collection is exactly that layout). Recommendation: merge, with a path-overlap test done before anything is touched; the UI-SPEC sentence becomes "never commits your own files" (corrected wording in A4).
2. **Git itself is not atomic on Windows.** Experiment: a fast-forward with one locked file left HEAD unchanged but wrote other files from the new version into the working tree. The Pull must therefore pre-check, and restore the affected paths from HEAD on failure (verified recovery sequence in A4). Case-only collisions (`Foo.kicad_mod` vs `foo.kicad_mod`) merge "cleanly" in git and then overwrite a local file in the working tree (verified), so the overlap test must compare case-folded paths. A default merge also produces a conflict from a *directory rename* with disjoint file paths (verified); `-X no-renames -c merge.directoryRenames=false` removes it (verified).
3. **`core.askPass` bypasses `GIT_TERMINAL_PROMPT=0`.** A configured askpass helper opened for a 401 even with terminal prompts disabled (verified); the app promise "never asks for a password" requires clearing it (`-c core.askPass=` and `GIT_ASKPASS=` both verified). The catalog runner's `credential.helper=` clearing must NOT be copied: Push and Pull need the user's helper.
4. **Ties should be only "two changed parts in the same `.kicad_sym`"**, not shared footprints or 3D models (those can be committed with whichever part is ticked; the other row simply disappears). Partial commit of one library file is feasible (temp index + `hash-object --path`, experiment in B2) but needs gate, probe and allow-list changes; recommend tying now and keeping the splice as a later, separate plan.
5. **Per-file `git cat-file` calls in `probe_commit` do not scale**: about 56 ms per call measured, so 1000 files is about 100 s in `_dirty_before` + `_identical_to_head`. For a plan built from `git status` those two checks are redundant and must be skipped or batched through one `status` call.

**Primary recommendation:** Build it in four layers in this order: (1) the nits + the shared sentences (cheap, unblocks everything), (2) `pending.py` (status to parts) + generalised `CommitPanel` + the Git menu skeleton + `Commit Changes (n)` button = the owner's acceptance case end to end, (3) `gitconfig.py`/History/`gitsync.py` (Remote, Check, Push, Pull) behind the already-built menu, (4) the `delete` op + users index, then Delete Part, then Replace. Add no dependency.

## Architectural Responsibility Map

Desktop app, so the tiers are the app's own layers (the web-tier table does not apply).

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Part rows from `git status`, ties, commit message text | Qt-free core (`pending.py`, `importer/commit_plan.py`) | — | Pure functions over git output and parsed KiCad files; testable without Qt |
| Commit execution, atomic gate, parent gitlink | Qt-free core (`importer/commit_step.py`, `commit_gate.py`, `gitops.py`) | Widget (`CommitPanel`) | Already built; generalise, do not fork |
| Network git (Check Remote, Push, Pull, Check Address) | Qt-free core, new `gitsync.py` | Worker thread + step window | Only module that lets git talk to the user's own remote; Cancel via `procs` tree kill |
| Local git config (remote URL, identity) | Qt-free core, new `gitconfig.py` | Dialogs | `config`/`remote` are on `test_gitops.py`'s forbidden list for `gitops`, so they get their own module |
| History read | `gitops.py` (`log`, `diff-tree` already allowed) | History dialog | Read-only, already in the allow-list |
| Delete/replace file transaction | Qt-free core (`importer/applier.py` + `importer/delete_part.py`, `importer/replace.py`) | Dialogs, Result view | Backups, containment, rollback already live there |
| Who uses a footprint / 3D model | Qt-free core (`importer/usage.py`, moved from `planner._linking_symbols`) | — | Must be read from disk at plan time and re-checked at apply time; the scan result is part-blind |
| Menu, action bar, busy rules, dialogs, tests of enabled states | GUI (`main_window.py`, `widgets/*`) | — | Single sources of truth: `_build_menu`, `_refresh_busy_controls`, `_notify` |
| Sign-in | Git for Windows + Git Credential Manager | — | The app never sees, stores or logs a secret |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python | 3.14.4 (verified: `env/Scripts/python.exe --version`) | everything | project minimum, `pyproject.toml` `requires-python = ">=3.14"` |
| PySide6 | 6.12.0 (verified: `pyproject.toml` `dependencies = ["PySide6==6.12.0"]`) | all windows | already pinned |
| Git for Windows | project minimum 2.25 for local steps (`gitops.MIN_GIT_VERSION = (2, 25)`), 2.32 for network (`catalog/gitnet.py:55` `MIN_NET_GIT = (2, 32)`); dev machine 2.56.1.windows.1 (verified: `git --version`) | all git work | the only git the app drives, through `procs` |
| Git Credential Manager | 2.9.1 on the dev machine (verified: `git credential-manager --version`); system config has `credential.helper=manager` (verified: `git config --system --list`) | sign-in | D-06; ships with Git for Windows |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `urllib.parse` (stdlib) | 3.14 | remote address validation | the Remote window and `gitsync` |
| `hashlib`, `difflib` (stdlib) | 3.14 | stale-file hashes, file diffs (`importer/content.diff_text`) | commit step already uses them |
| `procs` (project) | — | the only process starter: `run_process`, `start_process` (stream, `CREATE_NO_WINDOW`, tree kill) | every git call |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| New dependency (GitPython, dulwich, keyring, requests) | stdlib + `git.exe` | Not needed: sign-in must be Git's own (D-06), everything else is a few git commands already wrapped; a git library would bypass `procs`, the allow-lists and the layering tests |
| `rebase` for Pull | `merge` (recommended) | Rebase rewrites local commits; the parent gitlink may then point at an unreachable commit |
| `git merge-tree --write-tree` for the overlap test | path-set rule from `diff-tree` | `merge-tree --write-tree` needs Git 2.38; the network minimum is 2.32 |

**Installation:** none. **Version verification:** no package is added, so no registry lookup applies.

## Package Legitimacy Audit

No external package is installed by this phase.

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| (none) | — | — | — | — | — | Nothing to approve |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
 user ──> Git menu / action bar button / tree context menu / import window
              │
              ▼
        MainWindow (single source of enabled state: _build_menu, _refresh_busy_controls,
              │      GitState cache refreshed off-thread; _notify for refusals)
              │
   ┌──────────┼──────────────────────────┬─────────────────────────┬──────────────────────┐
   ▼          ▼                          ▼                         ▼                      ▼
Commit Changes dialog        Remote / Check / Push / Pull   Name+Email / History     Delete Part / Replace
(CommitPanel generalised)    step windows (Cancel)          dialogs                   (question, Result view)
   │                           │                              │                        │
   ▼                           ▼                              ▼                        ▼
pending.py  ──status──> gitops.status_changes     gitsync.py (network)        gitconfig.py (local)   importer/usage.py (users, from disk)
  │ parts, ties, message     │ ls-remote / fetch / push      │ remote url, identity        │
  ▼                          │ analyse (diff-tree, rev-list)  ▼                             ▼
CommitPlan(files, message) ──> commit_gate.run_gate     procs.start_process           importer/applier.py (ops: write, delete)
  │                          │ apply: merge --ff-only /    (stream, kill tree)          importer/delete_part.py, replace.py
  ▼                          │ merge --no-ff + restore                                   │ backup -> write/delete -> verify -> rollback
commit_step.probe/run_commit  ▼                                                           ▼
  │ commit --only <paths>   user's Git credential helper (GCM) <──> browser sign-in      Custom/ files  ──> CommitPlan(deleted=True) ──> Commit step
  ▼
Custom repo (+ optional parent gitlink commit)
```

### Recommended Project Structure
```
kicad_lib_manager/
├── counts.py                 # NEW stdlib-only plural/library-count helper (nit 1); selftest imports it
├── gitops.py                 # + status_changes (XY), commit_log, commit_name_status, head_blob batch helpers; allow-list stays except where noted
├── gitconfig.py              # NEW local config: remote get/set/remove, identity read/write (own tiny allow-list: config, remote)
├── gitsync.py                # NEW the only module that lets git talk to the user's remote; imports models, procs, gitops
├── pending.py                # NEW what is not committed, by part (Qt-free)
├── importer/
│   ├── usage.py              # NEW users of a footprint / 3D model (moved from planner._linking_symbols)
│   ├── delete_part.py        # NEW plan + apply of Delete Part
│   ├── replace.py            # NEW plan wrapper of Replace (calls build_plan twice) + field diff
│   ├── applier.py            # + FileOp kind "delete", InstallResult.removed, shared op runner
│   ├── commit_plan.py        # + pending/replace/delete messages, CommitPlan.replaced/removed
│   └── commit_step.py        # + states no_identity, branch/head on every probe, skip head compares for pending plans
└── widgets/
    ├── commit_changes_dialog.py, remote_dialog.py, git_step_dialog.py,
    ├── history_dialog.py, git_identity_dialog.py, delete_part_dialog.py (+ result window)
    └── commit_panel.py, import_dialog.py, import_result.py, library_table.py, main_window.py, help_dialog.py (edited)
```

### Pattern 1: A `GitCore` seam, like `ImportCore`
**What:** a frozen dataclass of callables (`probe_pending`, `check_remote`, `push`, `pull`, `read_identity`, ...) that dialogs call and tests replace (`kicad_lib_manager/widgets/import_dialog.py:372-391` is the model: `ImportCore` with `probe_commit: Callable = probe_commit`).
**When to use:** every new window; keeps real git out of offscreen tests.

### Pattern 2: Plan, show, back up, write, verify, roll back
**What:** delete and replace are `InstallPlan`-style value objects executed by one transaction (`importer/applier.py:346-431` `_transaction`), never ad-hoc `unlink` calls.

### Pattern 3: One network runner with argv/env built from scratch
**What:** `gitsync` builds `[git, "--literal-pathspecs", "-c", ..., "-C", custom, sub, ...]` and an environment dict from scratch (the `catalog/gitnet.py:117-150` shape) but with a *different* policy table (A1).

### Anti-Patterns to Avoid
- **Copying `catalog/gitnet.py:26-46` `_BASE_CONFIG` wholesale.** It clears `credential.helper` and sets `GIT_CONFIG_GLOBAL` to the null device (`gitnet.py:142-143`); that makes sign-in impossible and hides the user's identity.
- **Adding `push`, `fetch`, `merge`, `config`, `remote` to `gitops.ALLOWED_SUBCOMMANDS`.** `tests/test_gitops.py:36-46` (`EXPECTED_ALLOWED`, `FORBIDDEN_SUBCOMMANDS`) and `:76-78` assert the set is exact and that these names are forbidden; `tests/test_catalog_layering.py` forbids the commit path from importing network modules.
- **`git add -A`, `reset --hard`, `clean`, `stash`, `--force`, `--amend`** anywhere (existing `FORBIDDEN_CONSTANTS` list).
- **Parsing git's human text for decisions** where a porcelain/exit-code form exists (push: `--porcelain`).
- **Per-file git processes** in loops over pending files (A cost of about 56 ms each, measured).

## Research Answers

Each answer: **Recommendation**, **Evidence**, **Confidence**. Tags: `[VERIFIED: ...]` read in the repo this session or proven by experiment; `[CITED: url]`; `[ASSUMED]`.

### A. Authenticated git for Check Remote, Push, Pull and Check Address

#### A1. The runner

**Recommendation.** Create `kicad_lib_manager/gitsync.py` (Qt-free; imports `models`, `procs`, `gitops` only). It owns every call that talks to the user's own remote plus the working-tree-changing Pull steps. Add `"gitsync"` to `NETWORK_MODULES` in `tests/test_catalog_layering.py` so the commit path can never import it, and register it in `tests/test_layering.py` `ALLOWED`. Do not touch `catalog/gitnet.py`.

Policy (argv `-c` items and environment), all verified on Git 2.56.1 unless marked:

| Setting | Value | Why | Evidence |
|---------|-------|-----|----------|
| `credential.helper` | **not cleared, not set** | D-06: the user's helper (GCM, system config) must run | `git config --system --list` shows `credential.helper=manager` [VERIFIED: experiment] |
| `GCM_INTERACTIVE` | **not set** (strip an inherited `Never`? no: leave the user's own value) | GCM must be allowed its own window; `gitnet.py:142` sets `Never` for the catalog | [CITED: GCM docs `credential.interactive`: "Permit or disable GCM from interacting with the user (showing GUI or TTY prompts)"] |
| `GIT_TERMINAL_PROMPT` | `0` | a `CREATE_NO_WINDOW` git has a hidden console; without this git can wait forever for typed input (already in `gitops._env`, `gitops.py:168`) | [VERIFIED: gitops.py:168 `"GIT_TERMINAL_PROMPT": "0"`] |
| `core.askPass` / `GIT_ASKPASS` | `-c core.askPass=` **and** `GIT_ASKPASS=` (empty) | a configured askpass runs even with terminal prompts off | [VERIFIED: experiment: with `core.askPass=<script>` the script was called and git printed `fatal: Authentication failed for ...`; with `GIT_ASKPASS=` empty or `-c core.askPass=` it was not called and git printed `fatal: could not read Username for '...': terminal prompts disabled`] |
| `protocol.allow=never`, `protocol.https.allow=always` | both | https only; blocks `ext::`, `file://`, ssh even if a remote was set by another tool | [VERIFIED: experiment: `fatal: transport 'file' not allowed`, `fatal: transport 'ssh' not allowed` for `ssh://...` and `git@host:o/r.git`] |
| `core.fsmonitor=false`, `submodule.recurse=false` | both | a repository config must not start a program; a pull must not recurse | pattern of `gitnet.py:31-34` |
| `http.lowSpeedLimit=1000`, `http.lowSpeedTime=120` | stall guard instead of an overall timeout | sign-in time is unbounded; transfers are not | pattern of `gitnet.py:36-39` (600 s there; 120 s is enough for the small `Custom` repository) |
| `advice.pushUpdateRejected=false` | optional | removes `hint:` noise from the Show box | [ASSUMED] |
| `GIT_LFS_SKIP_SMUDGE=1` (Pull) | set | a pulled `.gitattributes` could route checkout through `git-lfs` (system config defines `filter.lfs.*`, verified) and `.lfsconfig` could name another server | [VERIFIED: system config lists `filter.lfs.smudge`]; behaviour [ASSUMED] |
| `GIT_CONFIG_GLOBAL`, `GIT_CONFIG_NOSYSTEM` | **never set** | the user's identity and helper live there (`gitnet.py:143` nulls it; `gitops._env` strips all `GIT_*` except the four identity names) | [VERIFIED: gitops.py:151-169] |
| `GCM_TRACE*` | **strip** | GCM can write secrets to stderr, which the step window and log would show | [CITED: GCM `GCM_TRACE`: "If the value of `GCM_TRACE` is `true` or `1`, logs are written to standard error."] |

Shared with the catalog: all process starting through `procs.start_process` (`CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP`, stderr streamed split on `\r`/`\n`, `StreamedProcess.run(stop=, timeout=, on_line=)`), tree kill on Cancel (`StreamedProcess.kill` -> `kill_tree` -> `taskkill /T /F /PID`, `procs.py:127-141`, `:211-227`), credential stripping of every output line (`strip_userinfo`, `gitnet.py:153-155`: copy the one-line regex `(https?://)[^/@\s]+@` into `gitsync` and add a test that both agree; do not import `catalog.gitnet`, which the commit path must not reach), `LC_ALL=C` so every pattern in A3 is English, `GIT_OPTIONAL_LOCKS=0`.

Where the remote is read: `git config --get remote.origin.url` through `gitconfig.py` (not the config file), and refuse early (no process) when the stored value fails the https validator (a `git@...` or folder remote set by another tool): sentence in A5. Note `remote.origin.pushurl` can differ from `url` (verified: `git remote get-url --push origin` printed the pushurl); treat a pushurl as "not supported, remove it with a Git tool" (A5).

**Does GCM still open its window and the browser from a console-less git with `GIT_TERMINAL_PROMPT=0`?** Cannot be proven without triggering a real sign-in, which this research was forbidden to do. Documentation: `GIT_TERMINAL_PROMPT` is git's own switch for its terminal username/password prompt; GCM's own switches are `GCM_INTERACTIVE`/`credential.interactive` (all interaction) and `GCM_GUI_PROMPT`/`credential.guiPrompt` ("If an equivalent terminal/ text-based prompt is available, that will be shown instead"), and the `browser` mode "requires a GUI" [CITED: GCM docs environment.md and configuration.md]. A GUI window is a separate top-level window, independent of the hidden console that git and GCM inherit from a `CREATE_NO_WINDOW` parent (no console flashes were reported in the Phase 21 hand test for plain git calls) [ASSUMED for GCM specifically]. Treat as **Assumption A1: one owner hand test with a real GitHub repository** (UAT checkpoint in plan "docs and hand test").

**When GCM is not installed** (an option in the Git installer): git has no helper, GitHub answers 401, and with terminal prompts off git prints `fatal: could not read Username for 'https://github.com': terminal prompts disabled` [VERIFIED: experiment with a 401 server and no helper]. That is the same text as "the user cancelled GCM", so detect it up front: `git config --get-all credential.helper` empty -> use the "no sign-in helper" sentence in A3 instead of "sign in when the browser opens".

**Confidence:** HIGH for the table rows marked verified; MEDIUM for GCM GUI behaviour (A1).

#### A2. Timeouts and Cancel

**Recommendation.** No overall timeout shorter than sign-in can take: `ls-remote` and `fetch` 600 s total, `push` 1800 s, plus the low-speed stall guard above; all stop on Cancel at any moment. The step window's "Still waiting" line after 15 s (UI-SPEC section 4) needs no extra machinery: `StreamedProcess.run` polls `stop()` at least every 0.2 s (`procs.py:229-287`).

Cancel ends `git`, `git-remote-https` and the credential manager because `kill_tree` uses `taskkill /T /F` on the git process id: every descendant at that moment is ended [VERIFIED: procs.py:127-141]; the browser GCM opens is started through the shell and is not a descendant, so the user's browser is not killed (which is what we want) [ASSUMED]. Cancel is only offered while no local write has started: the local apply stage of Pull is short and not cancellable (A4), so "Cancelled. Nothing was changed." stays true; the fetch only adds objects and moves the remote-tracking branch.

**Confidence:** HIGH (mechanism), MEDIUM (GCM process shape).

#### A3. Classifying failures in plain words

**Recommendation.** One pure function `classify(run) -> Failure` in `gitsync.py` over `(returncode, stdout lines, last 40 stderr lines)`, ordered rules, first match wins, everything else = "refused for another reason" with the Show box. Push uses `git push --porcelain` so the result is read from stdout status lines, not from stderr prose.

Exact git texts under `LC_ALL=C`, Git 2.56.1.windows.1 (verified by experiment against local bare repositories and a loopback HTTP server answering 401/403/404/500 with credential helper and askpass absent):

| Category (UI-SPEC sentence key) | Match | Evidence |
|---------------------------------|-------|----------|
| not reachable | `Could not resolve host:` ; `Failed to connect to` ; `Could not connect to server` ; (also `Connection timed out`, `SSL certificate problem`) | first three [VERIFIED: `fatal: unable to access 'https://no-such-host.invalid/x.git/': Could not resolve host: no-such-host.invalid`; `... Failed to connect to 127.0.0.1:1 after 0 ms: Could not connect to server`]; last two [ASSUMED] |
| sign-in refused or cancelled | `could not read Username for` together with `terminal prompts disabled` ; `Authentication failed for` ; `The requested URL returned error: 403` | [VERIFIED: 401 -> `fatal: could not read Username for 'http://127.0.0.1:PORT': terminal prompts disabled`; wrong secret -> `fatal: Authentication failed for '...'`; 403 -> `fatal: unable to access '...': The requested URL returned error: 403`] |
| repository not found | `repository '` ... `' not found` (404) ; also `Repository not found.` | [VERIFIED: `fatal: repository 'http://127.0.0.1:PORT/404/x.git/' not found`]; the `remote: Repository not found.` line [ASSUMED]. GitHub answers a private repository you may not see the same way, so the sentence says "does not exist, or you may not use it" (as the UI-SPEC already does) |
| push rejected, remote has news | porcelain line `!\trefs/heads/<b>:refs/heads/<b>\t[rejected] (fetch first)` or `(non-fast-forward)` | [VERIFIED: both outputs captured; exit 1] |
| push rejected, remote hook (protected branch, large file, private email) | porcelain `[remote rejected]` plus stderr substrings: `GH006` / `Protected branch update failed for`; `GH001` / `exceeds GitHub's file size limit`; `GH007` / `Your push would publish a private email address` | GH006 text [CITED: docs.github.com about-protected-branches: "remote: error: GH006: Protected branch update failed for refs/heads/main."]; limit [CITED: docs.github.com about-large-files: "GitHub blocks files larger than 100 MiB."]; GH007 phrase [CITED: dev.to article "Your push would publish a private email address"; GitHub docs: it checks "the most recent commit" and blocks "if the author email on that commit is a private email on your GitHub account"]. Match on the quoted phrases, case-insensitive substring; the exact `remote: error: GH00x:` prefixes [ASSUMED] |
| unsupported address | `transport '` ... `' not allowed` | [VERIFIED] (but validate before running, A5) |
| another Git program is using Custom | `Unable to create '` ... `index.lock': File exists` | [VERIFIED: `fatal: Unable to create '.../.git/index.lock': File exists.`] |
| nothing to push | porcelain `=\t...\t[up to date]` | [VERIFIED] |
| success | porcelain `*\t...\t[new branch]` or ` \t...\t<old>..<new>` | [VERIFIED] |

Other porcelain facts [VERIFIED]: stdout lines end with `Done`; `-u` on the first push writes `branch.<b>.remote` and `branch.<b>.merge`, which makes the existing `gitops.upstream_ahead` (`gitops.py:392-403`) work, so use `push -u` on the first successful push only.

Recommended user sentence for **GH007** (no jargon, points to the identity window, honest about the fix because the check is on the newest commit only): `✖ GitHub refused the push because your newest commit carries a private email address. Open Git > Git Name and Email... and use the private address GitHub shows in Settings > Emails (it ends in @users.noreply.github.com), make a new commit, then push again. Or switch off "Block command line pushes that expose my email" in those GitHub settings.` The same pattern for GH006 (`... does not let you push straight to {branch}; change the branch protection on GitHub`) and GH001 (`... a file is larger than the 100 MB limit; keep that file out of Custom`).

**Confidence:** HIGH for the verified rows, MEDIUM for GitHub prose, LOW for the unverified `[ASSUMED]` fragments (keep them as second-level matchers; the fallback sentence plus the Show box covers a miss).

#### A4. The clean-update test for Pull (D-07)

**Recommendation.** Fetch, then analyse **locally and read-only**, then apply with a guaranteed restore. Merge, not rebase; fast-forward when possible.

Flow (all steps after 1 are local and fast):
1. `fetch --no-tags --no-recurse-submodules --progress origin +refs/heads/<b>:refs/remotes/origin/<b>` (verified: an explicit refspec works with no `remote.origin.fetch` configured, and `rev-list --left-right --count HEAD...refs/remotes/origin/main` gave `1 1`). Probe first with `ls-remote --heads origin`: empty output = empty remote (verified exit 0, no output), a missing branch makes `fetch` print `fatal: couldn't find remote ref refs/heads/<b>` (verified).
2. Preconditions (no process changes yet): on a branch (`current_branch`), `busy_operation` is None, identity known for the combine case, **no staged changes** when a combine is needed (verified: `git merge --no-ff` with a staged unrelated file refused with `error: Your local changes to the following files would be overwritten by merge: staged.txt` and exit 2, nothing changed), `merge-base HEAD <tracking>` exists (exit 1 and no output means no common history; verified, A5).
3. Relation: `rev-list --left-right --count HEAD...<tracking>`: `0 n` = fast-forward; `m 0` = nothing to pull; `m n` = diverged.
4. Diverged: `diff-tree -r --no-renames --name-status -z <mb> HEAD` and `... <mb> <tracking>` give the two changed-path sets (verified output). Refuse unless **disjoint** under these rules, which are stricter than git's own: compare case-folded paths (verified hazard: remote adds `Foo.txt`, local adds `foo.txt` -> `git merge` printed "Merge made by the 'ort' strategy" with exit 0 and the Windows working tree ended with one file whose status was ` M foo.txt`, i.e. a local file silently overwritten); treat a path that is a directory prefix of a path on the other side as an overlap (file/dir collision); a delete on one side and an edit on the other is the same path, so it overlaps.
5. Uncommitted files in the way: `status` paths (staged, unstaged, untracked, case-folded) intersected with `diff-tree HEAD <tracking>` paths (fast-forward) or with the remote side's changed set (combine). Non-empty -> the "uncommitted files in the way" sentence, nothing changed (git itself also refuses, verified, but its text is not plain).
6. Apply: fast-forward = `merge --ff-only <full sha>`; combine = `-c merge.directoryRenames=false merge --no-ff --no-edit -X no-renames -m "Merge changes from {host}" <full sha>`. Verified: without those options a directory rename on one side plus a new file in the old directory on the other produced `CONFLICT (file location)` and a conflicted index (`AU libs/r`); with them the merge was clean with exit 0 and the new file stayed in the old directory. Post-condition check after any merge: `ls-files -u` empty; on a non-zero exit run `merge --abort`.
7. **Failure or lock mid-apply (verified, important):** a fast-forward with `d/z.txt` held open read-only by another process printed `error: unable to unlink old 'd/z.txt': Invalid argument`, exit 1, left **HEAD unchanged** but had already written the new `x.txt` and created untracked `d/n.txt`. Restore = for every path in the pre-computed change set: modified or deleted -> `checkout HEAD -- <paths>`; added -> remove if still untracked. Verified: afterwards only the user's own unrelated edit remained. Because step 5 proved those paths were clean, nothing of the user's is lost. If the restore itself fails, name the paths and say nothing else is changed. **Superseded in part at planning (22-17):** `HEAD` is right only while the branch has not moved; the restore goes to the commit recorded before the first write and moves the branch back too. Optionally pre-test lockability by trying to open each to-be-replaced file for writing before starting (cheap, catches the common case).
8. Cancel: only during step 1. From step 6 on the stage is uninterruptible (UI-SPEC step window: disable Cancel with the commit panel's `... cannot be stopped halfway` wording).

**Why merge and not rebase.** Rebase rewrites local commits. When the collection root is a parent repository that records `Custom`'s commit (the owner's layout; `commit_step._parent_mode`/`committed_gitlink`, `commit_step.py:188-203`, `gitops.py:299-305`), a rebase can leave the parent's recorded gitlink pointing at a commit no branch contains. A merge adds one commit and rewrites nothing. The path-overlap rule means git never has to merge file contents, so no conflict can arise.

**The UI-SPEC sentence "A Pull never ... commits for you" (section 4, last paragraph) cannot stay true** for the combine case. Corrected wording: `A Pull never writes a library file with conflict markers, never changes the branch and never commits your own files. When you and {host} changed different files, Git records the combination as one commit with a standard message.` Result sentence (UI-SPEC already says "combined them with your {m}") should add `(one new commit)`; the merge commit needs a committer identity, so the combine case refuses with the no-identity sentence when `identity_known` is false while a fast-forward does not need one. Hooks: `post-merge`/`pre-merge-commit` of the user's own repository run (consistent with the "hooks always run" rule); not disabling them is a deliberate choice recorded in Open Questions.

**Confidence:** HIGH (every step of the analysis and the failure mode was reproduced).

#### A5. Cases the UI-SPEC does not cover

| Case | Behaviour | Plain sentence |
|------|-----------|----------------|
| Remote has no history in common (GitHub repository created with a README) | `merge-base` exit 1 (verified; `git merge` says `fatal: refusing to merge unrelated histories`, exit 128; `push --porcelain` says `[rejected] (non-fast-forward)`). Check Remote, Push and Pull all stop before any write. Never `--allow-unrelated-histories`. | `✖ {host} already holds different work: that repository was not made from Custom (for example, it was created with a README). Nothing was sent or changed. Create a new empty repository (no README, no .gitignore, no licence), then use its address in Git > Remote....` |
| Remote set earlier as `git@...`, ssh or a local folder | Validate `remote get-url origin` with the same https validator before running anything; no process starts. | `✖ The remote of Custom is not an https web address, so this app cannot use it. Open Git > Remote... and save the https address of the repository.` |
| `remote.origin.pushurl` present | Same refusal (Push would go elsewhere than Check/Pull read). | `✖ Custom sends to a different address than it reads from. Remove the extra push address with a Git tool outside this app, or save the address again in Git > Remote....` |
| Remote's default branch differs from the local branch | Always use the local branch name as `refs/heads/<b>`. `ls-remote --symref origin HEAD` (verified output `ref: refs/heads/main	HEAD`) tells whether the remote default differs; mention it only in the Show box. A remote without that branch: Check says `{host} has no branch {b} yet: you have {a} to push.`; Push creates it (porcelain `[new branch]`, verified); Pull says nothing to pull. | `{host} has no branch {branch} yet: you have {a} to push.` |
| Custom not on a branch (typical for a submodule left detached) | Check Remote, Push, Pull refuse; the Commit Changes window already offers `Switch to main` (section 9b texts). | `✖ Custom is not on a branch, and Git can only push or pull a branch. Switch Custom to main (Git > Commit Changes... offers it), then try again.` |
| No sign-in helper installed | detect `credential.helper` empty before running; also reclassify the `terminal prompts disabled` failure | `✖ Git on this computer has no sign-in helper, so it cannot sign in to {host}. Reinstall Git for Windows and keep the sign-in helper option ticked, then try again.` |
| Another Git program holds the repository | `index.lock` match | `✖ Another program is using Custom right now. Close it (or wait a moment), then try again.` |

#### A6. Semantic breakage after a clean combine

Example: the remote deletes a footprint; a part added locally still links it (different files, so no overlap). **Recommendation:** after any Pull that changed files, the main window rescans `Custom` quietly (UI-SPEC already says so); compare the count of atomic-failing parts before and after using the scan result held in `MainWindow._scan_result`; when it grew, add one amber line to the step result and the log: `⚠ After this update {n} parts no longer pass the atomic rule: {names}. Open Libraries > Check Atomic Parts... to see why.` Never revert automatically. The scan already runs the atomic check and the commit gate would block committing the broken part, so no new rule is needed.

### B. What is not committed, by part

#### B1. From git status to part rows

**Recommendation.** New Qt-free `kicad_lib_manager/pending.py` with `pending_changes(repo_root, *, git=None) -> PendingChanges` (parts, other_files, issues) and one `gitops.status_changes(ctx, repo) -> list[StatusEntry(xy, path)]`.

Steps:
1. **Status.** `git status --porcelain=v1 -z --untracked-files=all --no-renames`. `--no-renames` makes a rename two entries (delete + add), so removed names are never hidden behind a rename's second NUL field (which `gitops.status_entries` skips, `gitops.py:366-375`). Verified outputs: new repo with no commit: `?? .gitignore|?? 3DModels/.gitkeep|?? Footprints/Atomic_Footprints.pretty/.gitkeep|?? README.md|?? Symbols/Atomic_A.kicad_sym` ; tracked edit: ` M Symbols/Atomic_A.kicad_sym`. The branch of an unborn repository is readable: `symbolic-ref -q --short HEAD` printed `main` while `rev-parse -q --verify HEAD` exited 1 (verified), which is the root of the "branch not available" nit. Unmerged codes (`U`) -> refuse with the unfinished-step sentence.
2. **Classify each path** (relative to `Custom`): `Symbols/<lib>.kicad_sym` -> `symbol_lib`; `Footprints/<x>.pretty/<n>.kicad_mod` -> `footprint`; `3DModels/**` -> `model`; everything else -> `doc` (same kinds as `commit_plan.CommitFile.kind`; the migration's `_kind_of` at `importer/migration/commitplan.py:33-41` is the existing mapping to reuse).
3. **Symbol-level diff of each changed `.kicad_sym`.** Generalise `changes.symbol_changes` (`changes.py:81-111`, which returns only new/changed from the work-tree file) into a function returning `{name: added|changed|removed}`: a file absent from the work tree (` D`) means every HEAD symbol is removed; a file absent from HEAD (`??`) means every symbol is added; otherwise compare `sexpr.token_stream` per symbol, whitespace and line-ending insensitive (so `core.autocrlf=true`, Git for Windows' default, is harmless: verified `core.autocrlf=true` in the system config, and `cat-file --filters` is what `gitops.head_blob`, `gitops.py:337-344`, already uses). `changes.py:119` currently says "deleted since the last commit: there is no row for something that is gone": that is the gap. A `.kicad_sym` in status whose symbol diff is empty (header or whitespace only change) goes to Other files.
4. **Part to files.** A part owns (a) its library file, (b) the footprint file its `Footprint` field resolves to (`Atomic_Footprints:<name>` -> `Footprints/Atomic_Footprints.pretty/<name>.kicad_mod`) when that file is in the changed set, (c) the model file named by that footprint's `(model "${CUSTOM_3DMODEL_DIR}/<file>")` (`atomic_check.CUSTOM_MODEL_PREFIX`, `atomic_check.py:32`) when that file is in the changed set. For a removed part use the HEAD text of the symbol and of the footprint. Resolve names through exact directory listings only (see Security: never build a path from link text). The existing resolvers are `commit_gate._footprint_text` (own Footprint else nearest `extends` ancestor, `commit_gate.py:126-139`) and `commit_gate.linked_custom_files` (`:429-475`); reuse them.
5. **Other files** = every changed path no part owns: README, `.gitignore`, `.gitkeep`, a footprint or model no changed part links (this is exactly the UI-SPEC wording, section 3), a library file with only non-part changes, anything outside the three known folders.
6. **Special cases:** derived symbols (`extends`): the part row is the symbol that changed; `commit_gate._with_changed_parents` (`:107-123`) already treats descendants of a changed parent as changed for judging; renames inside a library = one Removed + one Added row; non-`Atomic_` libraries in `Custom/Symbols` still get part rows (the gate skips them, `commit_gate.py:370-372` `is_atomic`); a footprint-only edit made in KiCad has no changed part, so it lands in Other files (UI-SPEC section 3 already says so); two parts sharing one footprint show the file under both rows ("shared with") and committing either commits it.

**Confidence:** HIGH.

#### B2. Two parts in one `.kicad_sym`

**Recommendation: tie by library file, only for `.kicad_sym` files.** All changed parts of one library file tick and untick together; the muted note and the live note of UI-SPEC section 3 apply. Do **not** tie shared footprints/models: committing them with whichever part is ticked is harmless, and the other row disappears on the next refresh.

What is committed exactly: the full work-tree content of every ticked part's files (`commit --only` with the path list, i.e. `gitops.commit_paths`, `gitops.py:477-483`), plus the Other files group when ticked. Nothing else; never `add -A`.

Alternative evaluated and **not recommended for this phase**: commit a library version that holds only the ticked parts. Feasibility proven in a scratch repository with `core.autocrlf=true` and CRLF files:
```
printf '<HEAD text + ticked part blocks, work-tree form>' | git hash-object -w --stdin --path=<file>   # clean filter applied: stored LF
GIT_INDEX_FILE=<tmp> git read-tree HEAD
GIT_INDEX_FILE=<tmp> git update-index --add --cacheinfo 100644,<blob>,<file>
GIT_INDEX_FILE=<tmp> git commit -F <msg>          # real index is now stale ("MM <file>")
git reset -q -- <file>                            # refreshes the real index entry; work-tree untouched -> " M <file>"
```
Result verified: HEAD held only the ticked block, the work tree kept both. Cost and risk: `gitops._env` strips every `GIT_*` variable (`gitops.py:159`), so `run_git` needs an `env` parameter; `hash-object`, `update-index`, `read-tree` join `ALLOWED_SUBCOMMANDS` (the exact-set test must change); a crash between commit and reset leaves a harmless `MM` state; the text splice (insert, replace, drop a symbol block, `kicad_files.symbol_insert_edit` / `symbol_replace_edit`, `unit_library_text`) is new code; **the gate would have to be told which parts are ticked** (`commit_gate.run_gate` judges every symbol of a committed library that differs from HEAD, `commit_gate.py:382-392`, so an unticked failing part would still block); stale checks (`changed_since_install`) and the post-commit `commit_files` comparison assume whole files. Frequency argument: ties only arise when two uncommitted parts of the same category are in one file (the owner's case does not: LM324N is the only uncommitted part in its file), and D-02's "untick the failing part" only loses when the failing part shares a file with a good one. Keep the splice as a later optional plan.

**Confidence:** HIGH (design and experiment), MEDIUM that the owner is content with ties (Open Question 2).

#### B3. Generalising the Commit step

How it decides files and gate today:
- Files: `CommitPlan.files` built by `build_commit_plan` from `InstallResult.touched` (`commit_plan.py:99-162`); migration builds its own with `deleted=True` files and a plan-supplied `message` (`importer/migration/commitplan.py:59-107`). `default_message` returns `plan.message` when set (`commit_plan.py:272-302`).
- Gate: `commit_gate.run_gate(ctx, cplan, kicad_fp_dir)` judges symbols of committed atomic libraries that are new or differ from HEAD (blocking) and older failures (noted), plus symbols linking committed footprints/models (`commit_gate.py:345-417`); it skips `deleted` files (`:368-369`).
- Probe/run: `probe_commit` (`commit_step.py:340-403`) and `run_commit` (`:847-930`); `_precheck` re-runs the gate and the stale rule (`:523-579`); parent bump through `commit_parent_ref` (`:617-638`).

What to generalise:
1. `pending.build_pending_commit_plan(pending, ticked_ids, message) -> CommitPlan`: `CommitFile(rel, display, path, kind, expected_sha256=<hash now>, base_sha256=<HEAD blob hash or None>, deleted=<bool>)`, `symbol=""`, `library="Custom"`, `message=<built text>` exactly as the migration plan does. Everything downstream (gate, stale rule, parent option, outcome) then works unchanged.
2. **Skip the per-file HEAD comparisons for pending plans.** `_dirty_before` and `_identical_to_head` call `gitops.head_blob` once per file (`commit_step.py:224-269`); measured here: 50 `git cat-file --filters` calls took 2.79 s (about 56 ms each) [VERIFIED: experiment], so 1000 files cost about 100 s while the UI-SPEC backstop wants the window open in under a second. For a plan built from status, every file is known to differ from HEAD: pass `dirty_before=frozenset()`, `identical=frozenset()` (add a `pending: bool` flag to `CommitPlan` or a parameter to `probe_commit`/`run_commit`), or compute "identical" once with a single `status --porcelain -z -- <paths>` call (a path absent from the output is clean). `run_commit` repeats `_identical_to_head` before writing (`:874`), same fix.
3. **Panel.** `CommitPanel` stays the one implementation (`commit_panel.py:131-849`); add: a flag that hides its own file list (the tree replaces it), `set_message_text()` plus a "user has typed" tracker driving `Write Message Again`, a `no_identity` state, a setter for the gate buttons' target, and the section 9b text changes. `_mark_files` loops over list rows and `self._plan.files[row]` (`:654-717`); keep the list hidden-but-filled so the existing code runs. Tick changes -> new `CommitPlan` -> `begin_reprobe(new_plan)` (`:363-376`) + a debounced probe.
4. **Per-part gate reasons.** Run the gate once for the all-ticked plan to fill reason rows (map `AtomicFailure(library, part, rule, text)` to part rows); on a tick change filter that result instantly for display and re-run the real probe (authoritative; `_precheck` re-runs the gate on click anyway, `commit_step.py:565`).
5. **First commit of a new collection.** Works today: the owner's LM358N commit succeeded on an unborn branch (Phase 21 hand test; `commit --only` with `add -N` for new paths, `commit_step.py:880-899`). `branch` is readable (B1 experiment) but `probe_commit` returns early with no branch for every "unavailable" reason (`commit_step.py:359-361`): read `current_branch` and `head_commit` before the identity/version checks so the label can say `Custom branch: main (no commits yet)` even when the identity is missing (the hand-test case).
6. **Parent option.** Unchanged: `_parent_mode` is `none` for a collection whose root is a plain folder (new collections), so the option is hidden (ROOT-09, `commit_step.py:188-203`); for the owner's submodule layout `gitlink` mode applies as in the import.

Tests that pin today's behaviour and must be updated together: `tests/test_commit_plan.py`, `tests/test_commit_step.py`, `tests/test_commit_gate.py`, `tests/test_commit_gate_panel.py`, `tests/test_commit_panel.py` (`:113` pins `_PARENT_TEXT`), `tests/test_commit_deletions.py`, `tests/test_import_dialog.py` (`:3443`), `tests/test_help_dialog.py` (`:423`), `tests/test_migration_dialog_run.py`, `tests/test_gitops.py` (`GIT_MODULES` scans `commit_step.py`, `commit_plan.py`, `commit_panel.py`, `import_dialog.py`, `migration/precheck.py` for forbidden whole-string constants such as `"push"`, `"fetch"`, `"--force"`, `"-a"`; the 9b sentences contain the words but are not those exact constants).

**Confidence:** HIGH.

#### B4. The count for `Commit Changes (n)`

**Recommendation.** `n` = part rows from `pending.pending_summary(repo_root)`: one `status` call plus, per changed `.kicad_sym`, one `cat-file` and two parses. Expected cost: a few hundred ms for a typical collection (git calls measured at about 56 ms each; parsing is what `changes.mark_changes` already does inside every scan). Run it through `widgets/background.run_in_background` (daemon thread, no QThread-abort risk, `background.py:147-190`), guarded by a generation counter like `_git_check_seq` (`main_window.py:4052-4088`), triggered at the places UI-SPEC section 2 lists: end of `_finish_scan` (`main_window.py:2116-2151`), after a commit, after Replace/Delete/Pull, when the import or Commit Changes window closes, after a folder switch. Not inside `ScanWorker` (the saved-scan path skips the change marking, and non-scan refreshes need a standalone job anyway). The same job computes the whole `GitState` (git found and version, `Custom` is a repository, branch, has commits, remote url and host, identity known, busy marker) so `aboutToShow` and the busy rules only read a cache and never run git on the GUI thread. Gate the button and items through the one list in `_refresh_busy_controls` (`main_window.py:1853-1892`) by adding the new actions to its tuple.

**Confidence:** HIGH (design), MEDIUM (real-collection timing: not measured on a real collection, which this research must not touch).

### C. Replace a part

#### C1. How the planner treats an existing part, and what Replace adds

Today (`importer/planner.py`): `existing_syms = {ref.name: ref for ref in find_symbols(target.root)}` (`:1389`); per symbol state: `new`, `identical` (block text equal after EOL normalisation, `:1413-1415`), or a symbol conflict `symbol:{library}:{default}` with Overwrite/Rename/Skip (`:1420-1445`); footprint and model go through `_decide_file` with keys `footprint:Atomic_Footprints:{name.casefold()}` and `model:{file.casefold()}` (`:1250`, `:1343`); an identical everything plan has no ops, `plan.is_noop`, and the dialog prints `noop_text` (`importer/form.py:338-339` "Nothing to install: this part is already in {library}.") and keeps Install disabled (`import_dialog.py:3087-3099`, `:3131-3132`). "Overwrite" of a footprint already warns that other parts are affected (`install.footprint_shared`, `planner.py:1357-1364`) and `_linking_symbols` (`planner.py:595-621`) already finds those parts.

Replace adds, and nothing else:
1. **One decision** that settles this part's three items, plus a facts object for the old part.
2. **Recommendation: do not change `build_plan`'s decision logic.** Add `importer/replace.py` with `build_replace_plan(...)` that (a) calls `build_plan` once without resolutions to learn the conflict keys, (b) derives resolutions: symbol -> `overwrite`; footprint -> `overwrite` when no other part links the old footprint, else `rename` (C2); model likewise, (c) calls `build_plan` again with those resolutions, (d) appends `delete` ops for orphans (C3) and returns the plan plus a `ReplaceInfo` (differences, removed files, kept files with their users). Add one field to `InstallPlan`: `installed_symbols: tuple[str, ...]` (final names that already exist in the target library; set where `present is not None`, `planner.py:1409`) so the dialog can show the box for the `identical` case, which today produces no conflict and no marker. A conflict that is another part's (e.g. the new footprint name equals a different existing footprint) stays an ordinary open conflict, as UI-SPEC section 7 requires.
3. **Keep mine needs no new engine.** The four fields map onto existing overrides: `datasheet`, `description`, `manufacturer` are `_TEXT_OVERRIDES` (`importer/plan.py:42`), keywords is one of the generated texts (`PartText`, `InstallOptions.keywords`, `plan.py:46-56`, `:88`); `form.build_options` already passes edited values and `cleared` (`importer/form.py:376-414`). Keep mine = set that override to the installed value (an installed empty value goes through `cleared`). `MPN` and `Value` get no tick, exactly as UI-SPEC says. **Superseded in part at planning:** Keep mine covers every field that differs, not only these four, because replacing the whole symbol block would otherwise drop a field added by hand. The four keep using the overrides; the other fields are carried over by `importer/replace.py` (plan 22-11, UI-SPEC section 7).
4. **Differences table** from two parsed blocks: pins count and per-pin number/name (`verify.symbol_pin_numbers`, `verify.py`, exists for numbers; add names), `Footprint` link, model file name, the four fields via `kicad_files.find_property`, and every other field via `kicad_files.list_properties` (see item 3).
5. **"Installed part not committed"** (amber line) = the part is in `changes.symbol_changes(...)` of its library or the library is untracked; one `cat-file` plus parse.
6. **Dialog integration points:** `import_dialog._update_install_state` (`:3071-3099`) button text and enabled state, `_render_strip` (`:3110-3135`), `_on_install_clicked` (`:3161-3180`, `core.apply_plan` becomes `core.build_replace_plan`/`apply_plan` through the `ImportCore` seam), `_conflict_rows` handling (`:2502-2543`), result view `import_result.py`.

**Confidence:** HIGH (code read), MEDIUM on effort (the dialog is 3,400+ lines).

#### C2. Name and reference rules (D-10)

**Recommendation.** Reuse the importer's own footprint rename rule: `_suggest_footprint_rename(default, mpn, taken)` gives `<FP>_<MPN>`, then the next free `<FP>_<MPN>_<n>` (`planner.py:624-631`, introduced for D-19). In Replace:
- Old footprint used by **other** parts (`usage.symbols_linking`) and the new footprint has the same name but different content: new file is `<FP>_<MPN>` (a `rename` resolution with the suggested name); the symbol's `Footprint` field points to it; the old file stays for the others. Same name and identical content: reused, nothing written (existing `install.footprint_reused`).
- Old footprint used by no other part: overwrite in place when the name is unchanged; when the new footprint has a different name, write the new file and mark the old for deletion.
- 3D model: file is `<MPN>.<ext>` (planner derives it from the final MPN, `planner.py:1190-1194`); an old model file is deleted only when no remaining footprint links it (`usage.footprints_linking_model`); if another footprint links it and the name collides, the planner's `suggest_free_name(..., casefold=True)` applies.
- All comparisons use case-folded names (Windows file names are case-insensitive; the planner already uses `casefold()` in conflict keys).

**Confidence:** HIGH.

#### C3. Deletions inside the install transaction

`importer/applier.py` has no delete; `importer/migration/applier.py` has the whole machinery (`_backup_all` `:356-380`, `_delete_with_retry` `:417-433` with a ~1 s retry for a locked file, `_rmdir_or_keep`, undo kinds `delete`/`rmdir`). **Recommendation: extend the install applier, do not call the migration applier.** The migration applier is bound to `MigrationPlan` and its messages/codes say "migration"; a third copy is worse than a small extension.
- `plan.py`: `FileOp.kind` gains `"delete"` (the dataclass comment lists `"mkdir" | "model" | "footprint" | "symbol_lib"`, `plan.py:118`); a delete op carries `path`, `base_sha256` (whole-file hash; required). Use the kind name `delete`, not `footprint`/`model`: `verify.verify_install` loads every op of kind `symbol_lib` or `footprint` (`verify.py:105-106`) and would fail on a missing file; `kicad_cli._gate` only reads ops with `data` (`applier.py:233`).
- `applier._preflight` (`:260-305`) already checks containment through `resolve().is_relative_to(custom)` and the freshness hash for ops with `base_sha256`; add the link refusal of `migration/applier._link_on_path` (`:140-152`) for delete ops.
- Backup: the existing loop backs up every op with `base_sha256` (`:374-397`), so a delete is backed up for free; rollback: the install `_Undo("file", restore, written, pre_image)` already restores a file from its pre-image (`:81-110`) which is exactly what undoing a delete needs.
- Write phase: a `delete` branch in `_write` (`:477-505`) after `_still_fresh`: unlink with the retry window, record `expected[key] = None`, append the undo entry, add the path to a new `InstallResult.removed` (not to `touched`).
- `build_commit_plan` (`commit_plan.py:99-162`) iterates `result.touched` and errors on a path with no op data (`commit.unknown_file`); add the removed paths as `CommitFile(..., expected_sha256="", base_sha256=op.base_sha256, deleted=True)` (the shape migration uses, `migration/commitplan.py:85`), and `CommitPlan.replaced`/`removed` for the message.
- `verify`: after the loop assert every deleted path is gone and every written file reparses.
- `preview.file_counts` gets a `removed` count for `✓ Ready to replace: {new} new, {modified} modified, {removed} removed, {unchanged} unchanged files`.

Tests that pin the applier: `tests/test_install_apply.py`, `tests/test_install_e2e.py`, `tests/test_install_gate.py`, `tests/test_import_preview.py`.

**Confidence:** HIGH.

### D. Delete a part

#### D1. Removing one symbol as a byte-preserving text edit

**Recommendation.** Use the pattern of `kicad_files.unit_library_text` (`kicad_files.py:604-621`): `Edit(previous_sibling.end, symbol.end, "")` through `sexpr.apply_edits`, with the file read by `kicad_files.load` (so `source.eol` and `source.bom` are kept) and written by `fsutil.encode_source(text, bom)` + the applier's atomic write.

Verified experiment (script over a synthetic `kicad_symbol_lib`, LF and CRLF, deleting the first, middle, last and only symbol): every remaining symbol block was byte-identical to its original (`kicad_files.block_text` compared), the file re-parsed, and deleting the only symbol left `(kicad_symbol_lib (version ...) (generator ...) (generator_version "9.0")\n)\n` (so "last part" is detectable by `find_symbols` returning nothing and D-15 deletes the file instead of writing that).

- **Unit sub-symbols** (`"NAME_1_1"`) are children of the symbol node and go with it.
- **A symbol other symbols `extends`:** `kicad_files.extends_name` and the chain walkers exist (`kicad_files.py:569-601`). Recommendation: **refuse**, naming the dependants (`{part} is the base of {names}, so it cannot be deleted on its own. Delete those parts first, or keep it.`); deleting dependants silently would break "one part at a time" and the question's list. A derived symbol itself deletes like any other.
- Case-insensitive name match is **not** used: part names compare exactly (the library scanner and `find_symbols` do), the planner's `case_clash` handles the other direction.

**Confidence:** HIGH (verified).

#### D2. Finding every user of a footprint and a 3D model

**Recommendation.** New `importer/usage.py` (Qt-free), moved out of `planner._linking_symbols` (`planner.py:595-621`; no test references it directly, verified by grep):
- `symbols_linking(layout, link, skip=(library, part)) -> list[(library, part)]`: bytes prefilter on the quoted link, parse only candidate files under the size and node caps, compare `Footprint` exactly; extend with the `commit_gate._footprint_text` fallback so a derived symbol that inherits its parent's `Footprint` counts as a user (conservative).
- `footprints_linking_model(layout, model_file) -> list[footprint path]`: prefilter `.kicad_mod` files by the case-folded file name, then compare the `(model ...)` path (`commit_gate._footprint_models`, `kicad_files.find_models`) after the `${CUSTOM_3DMODEL_DIR}/` prefix, **case-folded** (KiCad on Windows resolves model paths case-insensitively).

Why not the other indexes: `ScanResult.symbol_libs[].footprint_refs` are per library and part-blind (`models.py` `SymbolLibrary.footprint_refs`); `importer/footprint_index.py` indexes KiCad's *stock* footprints for suggestions (`build_index(kicad_fp_dir)`), not `Custom`; `atomic_check.repo_context` resolves one link to a file, not the reverse.

Freshness: compute when the question is built **and again inside the worker, before the backup** (the migration's `before_first_write` hook is the model, `migration/applier.py:493`): the plan stores the users it saw; if a to-be-deleted file gained a user, refuse with `Another part now uses {file}. Rescan the libraries, then try again.` The saved scan can be stale (the start reuses a saved scan when no library file changed, CLAUDE.md "Saved scan"), so it must not be the source.

**Confidence:** HIGH.

#### D3. Where it lives, preconditions, result and commit reuse

- `importer/delete_part.py`: `plan_delete(layout, rel_path, part, *, git=None) -> DeletePlan | Refusal` and `apply_delete(plan, *, backup_root, progress) -> DeleteResult`, built on the extended applier (C3) as an `InstallPlan`-free op list: edit op (`write` of the new library text, or `delete` of the library file when it was the last part, D-15) + `delete` ops for the footprint/model nobody else uses. Backup folder via the existing `installs/<stamp>_<library>` scheme with `INSTALL_BACKUPS_KEPT = 10` (`applier.py:40`).
- Preconditions (refusals as in UI-SPEC section 8): no scan running, no import/migration window, no catalog job, part still in the file at the read hash, source is `Custom` (D-13), not extended by another symbol, no link/junction on the path, not an add-on/third-party/Würth row.
- Result view: `ImportResultView` + a `Remove ...` `CommitPlan` (`message` supplied, `deleted=True` files; the symbol library file is `deleted=False` unless the last part). The existing Commit step shows removed files as `(deleted)` already (`commit_panel._fill_files`, `commit_panel.py:378-395`, MIG-04).
- Right-click: `LibraryTableWidget._build_context_menu` (`widgets/library_table.py:709-722`) shows `Rescan this library` only for `SymbolLibrary`/`FootprintLibrary` rows; part rows hold a `SymbolEntry` in `UserRole` (`library_table.py:486`) under a library item whose group carries `_SOURCE_ROLE`. Offer `Delete Part...` only when the item's `UserRole` is a `SymbolEntry`, its parent's `_SOURCE_ROLE` is `Custom` and `_ADDON_ROLE` is unset; emit a signal (`delete_part_requested(rel_path, name)`) like `library_rescan_requested`. The Libraries-menu item uses the tree's current selection.

**Confidence:** HIGH.

#### D4. KiCad running with the library open

Today: the importer is **warn-only** and after the fact (`import_dialog._start_kicad_check` -> `core.kicad_running` -> amber notice `KiCad is running. Reopen KiCad's Symbol and Footprint editors to see {library}.`, `import_dialog.py:3556-3566`; `atomic_fixes.FixPreview.kicad_running` is also a warning, `atomic_fixes.py:571`); the strict variant that refuses on an unknown answer exists for writes into KiCad's own folders (`kicad_process.kicad_running_strict`, `kicad_process.py:117`). **Recommendation:** Delete and Replace do the same as the importer: a non-blocking amber line from `kicad_running()` evaluated off the GUI thread (`KiCad is open (kicad.exe). It keeps a copy of the library in memory: close the Symbol Editor or reopen it after, or it can write the deleted part back.`), no refusal. A file KiCad really holds locked surfaces as the existing failure (`is in use and could not be deleted`, ~1 s retry) with full rollback. Whether KiCad keeps library files open is [ASSUMED] (it reads and releases them), hence warn-only.

**Confidence:** MEDIUM (behaviour of KiCad itself unverified).

### E. Git name and email, history

#### E1. Reading and writing the identity

**Recommendation.** `gitconfig.py` (own allow-list `{"config", "remote", "var"}`), using only options available since Git 2.8 (the minimum for the local steps is 2.25; do not use `--show-scope`, 2.26):
- Effective values: `git var GIT_AUTHOR_IDENT` (resolves environment, config and auto-detection; `gitops.identity_known` already uses it, `gitops.py:237-239`).
- Where they come from: separate reads `config --local --get user.name` (in a submodule this reads `.git/modules/<name>/config`, verified), `config --global --get user.name` (reads `~/.gitconfig` and the XDG file only), and merged `config --show-origin --get user.name`. Mapping to the four UI-SPEC phrases: `--local` present -> `Custom only`; else `--global` present -> `all your repositories`; else merged present (system config, include) -> `Git's own settings outside this app (your Windows account or the computer)`; else `not set`. The four `GIT_AUTHOR_*/GIT_COMMITTER_*` variables that `gitops._env` passes through (`gitops.py:50-55`) also override config: report them as the "outside this app" case. When `git var` succeeds only through auto-detection (Windows account + host name) show `not set` for the config fields (verified: an unset identity fails with `fatal: unable to auto-detect email address (got 'user@host.(none)')`, which is why `identity_known` is False on a machine without one).
- Writing: `config --local user.name <v>` / `user.email <v>` for Custom (verified in a submodule: it wrote the submodule's own config file); `config --global ...` only with the tick, and only after the "replace" confirmation when a different global value exists. Values are validated (UI-SPEC section 6) before any process starts and passed as separate argv items.
- Remote: `config --get remote.origin.url`, set with `git remote add -- origin <url>` (verified `--` is accepted) or `git remote set-url origin <url>`, remove with `git remote remove origin` (the remote-tracking branches go with it; mention nothing else).

**Confidence:** HIGH.

#### E2. Never touching the real account-wide Git settings

- **Tests:** `tests/conftest.py:521-549` (`_isolated_user_state`, autouse; the run-level guard is `pytest_sessionstart`/`pytest_sessionfinish`, `:265-317`) sets `HOME` and `USERPROFILE` to a per-test temp folder and `XDG_CONFIG_HOME` to a subfolder of it. Git for Windows resolves `--global` from `HOME`, so a `config --global` in a test lands in that temp folder; the system file is read-only and never written. Add, in the new test module: an assertion that `git config --global --list --show-origin` (or the path `gitconfig.global_path()` returns) is under the test's temp home before any write test runs, and add the real `~/.gitconfig` and `~/.config/git/config` to the run-level guard that already hashes the real app state and KiCad config (`tests/conftest.py:266-310`) so a leak fails the run. Fixture repositories keep their own protection: `tests/gitfixtures.py` sets `GIT_CONFIG_GLOBAL` to a file in the fixture folder and `GIT_CONFIG_NOSYSTEM=1` (`gitfixtures.py:100-110`); the app's own `run_git` strips both variables, so tests of the app code rely on repo-local config (`gitfixtures._local_config`, `:84-97`).
- **`--scratch-root` rehearsals:** the scratch folder redirects the app's own state (`userdirs.scratch_root()`, `settings_base()`, `kicad_config_base()`); it does not redirect Git. Recommendation: in a rehearsal (`userdirs.scratch_root() is not None`) **disable the "all my repositories" tick** with the tooltip `Not available in a rehearsal: your account-wide Git settings are not touched.`; the Custom-only write goes to the rehearsal collection's own repository config, which is the intended scope. Add a seam parameter `global_file: Path | None` to the writer so tests (and, if ever wanted, a rehearsal) point `GIT_CONFIG_GLOBAL` at a scratch file for that one call.

**Confidence:** HIGH.

#### E3. History

**Recommendation.** Add to `gitops.py` (both subcommands already allowed): `commit_log(ctx, repo, limit=500)` = `-c i18n.logOutputEncoding=UTF-8 log -n 501 -z --no-color --format=%H%x1f%ct%x1f%an%x1f%s%x1f%b` (note `-c` goes before the subcommand; `run_git` puts its own `-c core.quotepath=false` there, `gitops.py:195`, so the option belongs in the argv builder), decode UTF-8 with `errors="replace"`, split on NUL then `\x1f`; the 501st record only sets the "Showing the newest 500 commits." line. `%ct` epoch seconds -> local time in Python. Files of a commit: extend `commit_files` (`gitops.py:347-352`, `--name-only`) to `--name-status`; `diff-tree` prints **nothing** for a merge commit by default (verified), so add `-m --first-parent` (verified to list the files); cap at 200 entries in Python. An unborn repository: `git log` exits 128 `fatal: your current branch 'main' does not have any commits yet` (verified), so test `head_commit` first and show the empty state.

**Confidence:** HIGH.

### F. Cross-cutting

#### F1. Menus, action bar, busy rules, dialogs, and the tests that enumerate them

Single sources of truth in `main_window.py`:
- `_build_menu` (`:751-920`): create the `Git` menu between Libraries and KiCad (`menubar.addMenu("&Git")`, object name `menuGit`, `setToolTipsVisible(True)`, `setMinimumWidth(320)` as `libraries_menu.setMinimumWidth(352)` at `:777`); new `QAction` attributes named in UI-SPEC; `Delete Part...` goes into `libraries_menu` between Migrate and the second separator; the Git items refresh from `aboutToShow` like `settings_menu.aboutToShow.connect(self._refresh_library_actions)` (`:893`).
- `_refresh_busy_controls` (`:1853-1892`) is the one list: add `_act_commit_changes`, the action-bar button, `_act_pull`, `_act_delete_part` to the scan-disabled tuple and the catalog-gated tuple; Check Remote, Push, Remote..., History..., Git Name and Email... stay out of the busy rules (UI-SPEC section 1).
- Action bar (`:1203-1223`): `_import_bar_button`, `_rescan_btn`, `addStretch(1)`; insert the new button after `_rescan_btn`, `setMinimumHeight(self._import_bar_button.sizeHint().height())` as Rescan does (`:1216`); `setVisible` from the cached count, never a "checking" state.
- Windows: `_import_busy` (`:2670-2677`) lists the windows that make others busy; the new window-modal dialogs follow `_open_import`/`_open_migration` (`:2735-2781`, `:2826`) for refusals; `_notify` (`:3636`) for every refusal; `_check_checkout` (`:3064-3083`) gives the D-26 sentence for Pull, Replace, Delete.

Tests that enumerate or pin these (update in the same plans): `tests/test_menu_regroup.py` (`LAYOUT` list, `EXPECTED_SHORTCUTS` at `:57`, mnemonic uniqueness `:207`, busy sets `:335-370`, `test_menu_shortcuts_match_claude_md` `:522`, `test_claude_md_menu_bar_block_is_the_layout` `:546`, `test_menus_fit_the_longest_items` `:494`), `tests/menu_helpers.py` (reusable as is), `tests/test_help_dialog.py` (`test_help_shortcuts_complete` `:88`; the outline numbering test near `:940` hard-codes section numbers and `27 + len(CATALOG_SECTIONS) + ...`, so a new `git` page after `catalog` renumbers "Migrating" and later pages), `tests/test_main_window*.py` for the action bar, `tests/test_main_window_git_notice.py`.

**Confidence:** HIGH.

#### F2. The three nits and UI-SPEC section 9b: every place that pins an old text

(Found by grep this session; the planner re-greps before editing.)
- **Counts.** Code: `kicad_lib_manager/main_window.py:2183` (`Found {sym_count} symbol libraries, {fp_count} footprint libraries.`) and `:2332` (`Selected {added} footprint libraries linked ...`); `kicad_lib_manager/selftest.py:124-129` (pinned `wanted = "Found 1 symbol libraries, 1 footprint libraries."`, filter `"footprint libraries" in line`; new pin `Found 1 symbol library, 1 footprint library.`, filter becomes `line.startswith`/`"Found " in line`); `kicad_lib_manager/catalog/ops.py:806`; `kicad_lib_manager/widgets/catalog_dialog.py:256-257`, `:1595`, `:1598`; `kicad_lib_manager/widgets/catalog_pages.py:92`, `:94` (and its two helpers `leave_counts` `:162` and `kind_count` `:220`, plus `table_generator.library_counts` `:40`: three existing counting helpers, so create one `counts.py` and let them delegate). Tests: `tests/test_main_window.py:953`, `tests/test_catalog_dialog.py:592,608,624`, `tests/test_catalog_dialog_add.py:158`, `tests/test_catalog_dialog_kicad.py:421`, `tests/test_catalog_pages.py:445`, `tests/test_write_tables.py:503-510`, `tests/test_help_dialog.py:859`. Docs: `CLAUDE.md` already shows the number's form in its examples; `scripts/catalog/collection/*` and `scripts/split/collection/*` mention libraries in prose only. The compiled selftest line is the one place a stale pin breaks the build, so `scripts/build_installer.py` runs `--selftest` twice: run it once locally after the change.
- **Branch line.** `widgets/commit_panel.py:622-636` (`not available`, `detached HEAD`), `help_dialog.py`, tests `tests/test_commit_panel.py`, `tests/test_import_dialog.py`, `tests/test_help_dialog.py`, `tests/test_migration_dialog_run.py`, `tests/test_commit_step.py`, `tests/gitfixtures.py`.
- **Identity sentence.** `importer/commit_step.py:180-184` and `importer/migration/precheck.py:80-85` (the `user.name`/`GIT_AUTHOR_NAME` advice); tests `tests/test_commit_step.py`, `tests/test_atomic_uat.py`, `tests/test_githooks.py`, `tests/test_gitops.py`. One shared constant in `commit_step` (migration's precheck may not import the widget layer; both import `gitops`, so put the sentence in `gitops.py` or a tiny shared module).
- **9b table** (grep counts per old string): `detached HEAD` in `gitops.py`, `commit_step.py`, `migration/precheck.py`, `commit_panel.py`, `help_dialog.py`, tests `gitfixtures`, `test_commit_panel`, `test_commit_step`, `test_help_dialog`, `test_import_dialog`, `test_migration_dialog_run`; `git work tree` in `commit_step.py`, `precheck.py`, tests `test_commit_step`, `migrationfixtures`, `test_wurth_to_catalog` and `scripts/catalog/wurth_to_catalog.py` (a one-off script: leave it); `Also commit the Custom ref` in `commit_panel.py` (`:33`), `help_dialog.py`, tests `test_commit_panel` (`:113`), `test_import_dialog` (`:3443`), `test_help_dialog` (`:423`); `origin/main` in `gitops.py`, `commit_step.py`, `help_dialog.py`, tests `catalogfixtures`, `gitfixtures`, `test_commit_panel`, `test_commit_step`, `test_gitnet`, `test_gitops`, `test_import_dialog`; `is in progress in` in `gitops.py`, `commit_step.py`, `precheck.py`, `test_commit_step`; `git did not report`/`or newer is needed` in `commit_step.py`, `precheck.py` (and `collection.py`, `tests/test_collection.py` for `git init -b`, which is a different, creation-time text: decide explicitly); `Not pushed` in `commit_step.py` and three tests; `refused to switch`, `did not finish in time`, `reported a failure afterwards` in `commit_step.py` and tests. `Nothing to install`: `importer/form.py:339`, `tests/test_import_dialog.py:387-388`, `:2024-2033`, `tests/test_import_form.py:581`.
- UI-SPEC checker note: section 10 still quotes the old `but git ...` form beside its pointer to 9b; 9b wins.

**Confidence:** HIGH.

#### F3. The compiled app (Nuitka) and the installer

- New modules are picked up automatically: `packaging/nuitka-options.txt` has `--include-package=kicad_lib_manager`, and `build_installer.py` writes `_build_info.MODULES` by scanning the package; the selftest imports every module (`selftest.py:230-240` `_check_modules`), so each new module must import cleanly with no side effects.
- Starting git/GCM: all through `procs` (stream + `CREATE_NO_WINDOW`), which also strips the compiled app's own folder from PATH so git and GCM cannot load a DLL from it (`procs.py:77-98`); no new risk. GCM's own window is a separate process and is not suppressed by `CREATE_NO_WINDOW` (Assumption A1, owner hand test on the installed build).
- No network in `--selftest`; do not add a Git menu check to it. The only selftest change is the pinned scan line (F2). `scripts/check_installer.py` runs only on CI and does not read the app's log lines.
- Windows-only behaviour to remember: git processes started without a console need `GIT_TERMINAL_PROMPT=0` (hidden console can block on input); `taskkill /T` is the tree kill; file locks make git non-atomic (A4).

**Confidence:** HIGH (build mechanics), MEDIUM (GCM under the installed build).

#### F4. Suggested split into plans (smallest useful slice first)

Dependency notes: 22-03 needs 22-01 and 22-02; 22-05 and 22-06 need only the menu from 22-03; 22-08 needs 22-07.

| Plan | Content | Depends on | Delivers |
|------|---------|-----------|----------|
| 22-01 | Nits and shared sentences: `counts.py`, branch line (read branch/head on every probe), the identity sentence, section 9b rewording in `commit_step.py`, `precheck.py`, `commit_panel.py`, `help_dialog.py`; selftest pin; update every pinned test | — | nits closed; the hand-test sentences fixed |
| 22-02 | `gitops.status_changes`, `pending.py` (parts, ties, files, summary), `commit_plan` pending message builder, skip-HEAD-compare flag; slow real-git tests including the owner's acceptance fixture | 22-01 | Qt-free "what is not committed by part" |
| 22-03 | Git menu skeleton (all 7 items, tips, rules 1-11), `Ctrl+Shift+C`, `GitState` cache, `Commit Changes (n)` button, `CommitPanel` generalisation + `commit_changes_dialog.py`, `no_identity` state; update `test_menu_regroup.py`, CLAUDE.md menu blocks | 22-01, 22-02 | **Acceptance case end to end**: LM324N and MCP1703T-1202E_CB visible as not committed and committed from the app; LM358N's commit shown as not containing them |
| 22-04 | `gitconfig.py`, Git Name and Email window, `gitops.commit_log`, History window | 22-03 | GIT-04 |
| 22-05 | `gitsync.py` (runner, classification, Check Remote, Push), Remote... window (form checks, Check Address, Remove page), step window | 22-03 | GIT-03 minus Pull |
| 22-06 | Pull (analysis, apply, restore, post-pull rescan + atomic warning, D-26 sentence) in `gitsync` + step window | 22-05 | GIT-03 complete |
| 22-07 | `importer/usage.py`, applier `delete` op + `InstallResult.removed` + commit-plan removed files, `delete_part.py`, Delete Part question, Result window, tree context menu, Libraries item | 22-03 | PART-02 |
| 22-08 | `importer/replace.py`, `InstallPlan.installed_symbols`, replace box/table/keep mine/removed lists, `Replace Part`, result banner, replace commit message | 22-07 | PART-01 |
| 22-09 | User Guide `git` page, CLAUDE.md/README/templates, plain-language scan test, UAT: owner hand test with a real GitHub repository (GCM window, first sign-in, Cancel during sign-in, Push, Pull, GH007 if applicable) | all | release readiness before plan 21-15 |

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Credential storage, sign-in UI | any token/password field or store | the user's git credential helper (GCM) | D-06; a hand-made store is a security liability |
| Merging file contents | a three-way merge for `.kicad_sym` | refuse overlap (A4); let git combine disjoint files | D-07 says never mix two versions of a KiCad file |
| Process starting, Cancel, tree kill | `subprocess.Popen` in new modules | `procs.start_process` / `run_process` | `tests/test_procs.py` forbids other starters; handles `CREATE_NO_WINDOW`, PATH strip, tree kill |
| S-expression editing | regex on `.kicad_sym` | `sexpr.parse` + `Edit`/`apply_edits`, `kicad_files.*` | byte-preserving, verified for delete |
| Transactions with backup and rollback | `os.remove` loops | `importer/applier.py` (extended) | pre-image rollback, staleness hashes, containment |
| Unified diffs for the file viewer | difflib calls | `importer/content.diff_text` | existing view, size caps |
| Address parsing | string splitting | `urllib.parse.urlsplit` + the strict regex rules (Security) | userinfo, ports, `@` in paths |
| Plural forms | f-string `s` suffixes | one `counts.py` | three helpers exist already; the nit is exactly this |
| Reading `core.autocrlf`-safe file content | `open()` vs `git show` | `gitops.head_blob` (`cat-file --filters`) | already compares correctly under CRLF |
| Who uses a footprint | the scan result | `importer/usage.py` from disk | scan is part-blind and can be a saved copy |

**Key insight:** every "hard" piece already has a hardened, tested implementation in this repository; the work is wiring, not inventing. The two genuinely new pieces (a pull that cannot half-write, status-to-parts) are small pure functions that can be tested with local git.

## Common Pitfalls

### Pitfall 1: Git's working-tree update is not atomic on Windows
**What goes wrong:** a locked file aborts `merge --ff-only` after other files were already rewritten. **Why:** git updates files one by one. **Avoid:** pre-check clean paths, restore the affected paths from HEAD on failure, never `reset --hard`. **Warning sign:** `error: unable to unlink old '...'` (verified).

### Pitfall 2: Case-only collisions merge "cleanly"
**What goes wrong:** `Foo.kicad_mod` added remotely, `foo.kicad_mod` locally; git reports success, the work tree keeps one file. **Avoid:** case-folded path sets in the overlap test (verified).

### Pitfall 3: Directory renames create conflicts between disjoint paths
**Avoid:** `-X no-renames -c merge.directoryRenames=false` and `diff-tree --no-renames` (verified).

### Pitfall 4: Copying the catalog's credential clearing
**What goes wrong:** Push can never sign in. **Avoid:** separate policy table (A1).

### Pitfall 5: A configured askpass bypasses "terminal prompts disabled"
**What goes wrong:** a password dialog from the user's Git GUI appears, contradicting D-06. **Avoid:** `-c core.askPass=` and `GIT_ASKPASS=` (verified).

### Pitfall 6: "Terminal prompts disabled" means three different things
No helper, user cancelled GCM, never signed in. **Avoid:** check `credential.helper` first (A1/A5).

### Pitfall 7: Per-file git processes
About 56 ms each (measured). **Avoid:** one `status` call; skip `_dirty_before`/`_identical_to_head` for pending plans (B3).

### Pitfall 8: `commit_gate` ignores deleted footprints/models
A commit that deletes a footprint a part still links is not blocked (`_committed_footprints` skips `deleted`, `commit_gate.py:193-196`; the linked check never resolves a missing file). Add a pending-level check using `usage.py` (reason on the Other-files group) or accept as documented residual.

### Pitfall 9: A stale scan result as the "users" source
Saved scans are reused at start. **Avoid:** read from disk (D2).

### Pitfall 10: Building a path from link text
`Atomic_Footprints:..\..\Symbols\x` in a hostile symbol could name a file outside the footprint folder. **Avoid:** resolve names only against exact `os.listdir` results (the pattern of `commit_gate._custom_model_names`, `:420-426`), never join untrusted text.

### Pitfall 11: `diff-tree` is empty for merge commits
History and the commit-file check need `-m --first-parent` (verified).

### Pitfall 12: Unborn repository
`rev-parse HEAD` fails, `log` fails (`fatal: your current branch 'main' does not have any commits yet`), `symbolic-ref` works. Handle every read.

### Pitfall 13: Committed changes of an unticked part when the file is tied
Ties exist for a reason; do not offer a half tick (B2).

### Pitfall 14: Test layering
New network module must be added to `NETWORK_MODULES` (`tests/test_catalog_layering.py`); new `gitconfig`/`gitsync` need subcommand-set tests like `test_gitops.py:76-78`; `ImportCore`-style seams or the quick suite starts real git.

## Code Examples

Verified patterns (experiment unless noted).

### Network environment and argv (gitsync)
```python
# Source: shape of kicad_lib_manager/catalog/gitnet.py:117-150, with the A1 policy
_NET_CONFIG = (
    "protocol.allow=never", "protocol.https.allow=always",
    "core.askPass=", "core.fsmonitor=false", "submodule.recurse=false",
    "http.lowSpeedLimit=1000", "http.lowSpeedTime=120", "core.quotepath=false",
)  # credential.helper is NOT touched

def _env(environ=None):
    src = os.environ if environ is None else environ
    env = {k: v for k, v in src.items()
           if not k.upper().startswith("GIT_") and not k.upper().startswith("GCM_TRACE")}
    for name in IDENTITY_VARS:                       # as gitops._env keeps the four identity names
        if name in src: env[name] = src[name]
    env.update(GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="", GIT_OPTIONAL_LOCKS="0",
               GIT_EDITOR="true", GIT_LFS_SKIP_SMUDGE="1", LC_ALL="C")
    return env                                        # no GIT_CONFIG_*, no GCM_INTERACTIVE
```

### Push result from porcelain
```python
# git push --porcelain --progress [-u] origin refs/heads/<b>:refs/heads/<b>   (stdout captured)
# '*\trefs/heads/main:refs/heads/main\t[new branch]'          -> pushed (branch created)
# ' \trefs/heads/main:refs/heads/main\t8c724d9..60ef45f'       -> pushed n commits
# '=\trefs/heads/main:refs/heads/main\t[up to date]'           -> nothing to push
# '!\trefs/heads/main:refs/heads/main\t[rejected] (fetch first)' / '(non-fast-forward)' -> remote has news
# '!\t...\t[remote rejected] (...)' + stderr GH006/GH001/GH007 -> classify (A3)
flag, _, rest = line.partition("\t")
```

### Pull analysis (read-only)
```python
mb = run("merge-base", "HEAD", tracking)           # exit 1, no output: no common history
ahead, behind = map(int, run("rev-list", "--left-right", "--count", f"HEAD...{tracking}").split())
local  = changed(run("diff-tree", "-r", "--no-renames", "--name-status", "-z", mb, "HEAD"))
remote = changed(run("diff-tree", "-r", "--no-renames", "--name-status", "-z", mb, tracking))
if ahead and behind and collides(local.paths, remote.paths):        # casefold + dir-prefix rules
    return NotClean(sorted(overlap))
in_way = {p.casefold() for p in status_paths} & {p.casefold() for p in remote.paths}
# apply: merge --ff-only <sha>   |   -c merge.directoryRenames=false merge --no-ff --no-edit -X no-renames -m <msg> <sha>
# on failure: checkout HEAD -- <modified/deleted paths>; delete added paths that are still untracked
```

### Delete one symbol, other bytes untouched (verified)
```python
# Source: pattern of kicad_files.unit_library_text (kicad_files.py:604-621)
lib = next(c for c in loaded.root.children if c.head == "kicad_symbol_lib")
for i, child in enumerate(lib.children):
    if child.head == "symbol" and sexpr.unquote(child.children[1].text) == name:
        edit = sexpr.Edit(lib.children[i - 1].end, child.end, "")
text = sexpr.apply_edits(loaded.source.text, [edit])
data = fsutil.encode_source(text, loaded.source.bom)   # last symbol: delete the file instead (D-15)
```

### Status to entries (verified output shape)
```python
# git -C Custom status --porcelain=v1 -z --untracked-files=all --no-renames
# ' M Symbols/Atomic_A.kicad_sym\0?? .gitignore\0?? 3DModels/.gitkeep\0'   -> xy = entry[:2], path = entry[3:]
```

### Identity (verified)
```python
run("config", "--local", "--get", "user.name")      # in a submodule reads .git/modules/<n>/config
run("config", "--global", "--get", "user.name")     # ~/.gitconfig and XDG file only
run("var", "GIT_AUTHOR_IDENT")                      # effective; exit 128 when unknown
run("config", "--local", "user.name", value)        # write for Custom only
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `git merge` default (recursive/ort with rename detection) | ort with `merge.directoryRenames`; disable renames for a no-conflict guarantee | Git 2.33+ default ort | A directory rename makes a conflict from disjoint paths (verified) |
| `git merge-tree` as a dry run | `merge-tree --write-tree` | Git 2.38 | Above the app's 2.32 network minimum; path-set rule instead |
| Password over https | OAuth/browser via Git Credential Manager | GitHub removed password auth | The app never touches a secret (D-06) |
| `git restore`/`switch` | still `checkout HEAD -- paths` is enough | 2.23 | no new minimum needed |

**Deprecated/outdated:** `catalog/gitnet.py`'s `GIT_CONFIG_GLOBAL=nul` approach is right for foreign repositories and wrong for the user's own.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | GCM shows its own GUI/browser window when git runs under `CREATE_NO_WINDOW` with `GIT_TERMINAL_PROMPT=0` and no `GCM_INTERACTIVE` | A1 | Push/Pull cannot sign in; needs one owner hand test on the installed build; fallback is an explicit "open a terminal and sign in once" note |
| A2 | Cancel's `taskkill /T` also ends the GCM process and does not kill the user's browser | A2 | A stray GCM window after Cancel; UAT |
| A3 | The GitHub texts `Repository not found.`, `Invalid username or token`, `remote: error: GH00x:` prefixes, SSL/timeout wording | A3 | A miss falls back to "refused for another reason" plus Show box; acceptable |
| A4 | KiCad does not keep library files open, so Delete/Replace work while it runs | D4 | Locked-file failure with rollback; warn-only stays valid |
| A5 | A merge commit made by Pull is acceptable to the owner (D-07 wording "clean updates"; UI-SPEC "never commits for you") | A4 | Owner may prefer fast-forward only; then the combine case also refuses with "same-file" style sentence |
| A6 | `git config --global` in tests lands in the per-test `HOME` on this Git for Windows | E2 | A leak into the real file; mitigated by the added assertion and run-level guard |
| A7 | `GIT_ASKPASS=` (empty) suppresses `SSH_ASKPASS` fallback on other Git versions | A1 | `-c core.askPass=` alone verified on 2.56.1; keep both |
| A8 | Pulled `.gitattributes` could route through git-lfs; `GIT_LFS_SKIP_SMUDGE=1` prevents download | Security | Low: own repository |
| A9 | The owner's `Custom` is a submodule and may be detached, so Push/Pull will say "not on a branch" until switched | A5 | UX friction only |
| A10 | Commit Changes timing on a real collection stays well under a second for a few changed libraries | B4 | Slow button refresh; fallback: count only |

## Open Questions (RESOLVED)

Resolved by the orchestrator on 2026-12-07 from CONTEXT D-01 to D-16 and the discretion list; the owner was not asked again.

1. **Is a merge commit on Pull acceptable?** Known: rebase is unsafe for the parent gitlink; merge needs a commit. Unclear: whether the owner reads D-07's "clean updates" as fast-forward only. Recommendation: merge, worded as in A4; one owner question at planning time. **RESOLVED:** merge. D-07 already accepts a combine when both sides changed different files; the one new commit is how Git records it. Rebase is out (it rewrites commits the parent repository may record).
2. **Ties versus partial commit of one library file.** Known: ties are safe and cheap; partial staging is feasible (B2) but needs gate/probe/allow-list changes. Recommendation: ties now; revisit if the owner meets them often. **RESOLVED:** ties (CONTEXT discretion). Only parts whose changes share one `.kicad_sym` are tied; the window says why. The partial commit stays a later idea.
3. **After a Pull or a skipped commit, should the app offer the parent-repository record?** The Commit Changes item is disabled with nothing to commit, so a `parent_only` bump (`commit_step._parent_step`, `parent_only=True`) has no entry point. Recommendation: leave as is; the next commit carries the earlier commits (`_earlier`). **RESOLVED:** no new entry point. The next commit's parent option covers it, as today.
4. **Non-GitHub https hosts in Remote...?** UI-SPEC uses `{host}` generically. Recommendation: accept any https host with a strict host regex; GCM picks the provider by host. **RESOLVED:** any https host, with a strict host check. The texts use `{host}`.
5. **Hooks during Pull/Push.** Recommendation: user's own hooks run (consistent with commits); a hostile *local* repository config remains a residual risk shared with every existing git call. **RESOLVED:** the user's own hooks run, as they do for commits.
6. **Deleted-file linkage check in the gate (Pitfall 8).** Recommendation: add a reason on the Other-files group; owner may defer. **RESOLVED:** add it. A ticked deletion of a footprint or 3D model that a part still links blocks the commit and names the parts (the same rule as D-02; a commit must not break the atomic rule).
7. **Replace of a part whose `extends` family is larger than one symbol.** Replace one symbol only; refuse (with a sentence) when the chosen symbol has dependants, mirroring Delete. **RESOLVED:** refuse with a sentence, as Delete does.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Git for Windows | every Git item | yes | 2.56.1.windows.1 | menu items disabled with the rule-1 tip |
| Git Credential Manager | Push, Pull, Check Remote, Check Address | yes | 2.9.1 (`git credential-manager --version`) | "no sign-in helper" sentence (A5) |
| `env/Scripts/python.exe` | tests | yes | 3.14.4 | — |
| pytest, pytest-qt, xdist, timeout | tests | yes | `tests/test_gitops.py` + `tests/test_menu_regroup.py`: 75 passed in 6.4 s (`-n 0`) | — |
| Network / a real GitHub repository | the one hand test only | not used by tests | — | owner hand test (UAT) |
| KiCad install | `needs_kicad` tests only | not required | — | deselected with a printed count |

**Missing dependencies with no fallback:** none. **With fallback:** none.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.1.1 + pytest-qt 4.5.0 + pytest-xdist 3.8.0 + pytest-timeout 2.4.0 (`pyproject.toml`) |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` (`addopts = "-ra --strict-markers -n 8 --dist worksteal -m 'not slow'"`, timeout 300 s thread) |
| Quick run command | `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` |
| Single module | `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider -n 0 tests/test_<module>.py` (add `--full` for modules whose tests are slow) |
| Full suite command | `env/Scripts/python.exe -m pytest --full` (about 7 min per project memory) |

Rules to carry into every plan: a test that creates a real git repository is `@pytest.mark.slow`; no test uses the network (local `file://`/bare repositories with a test-only `allow_file` seam in `gitsync`, loopback HTTP server only for classification experiments, or canned stderr/porcelain text for `classify`); every window test uses the `dialogs` recorder and a `GitCore`/`ImportCore`-style seam; skip budget 10.

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| GIT-01 | status -> part rows (added/changed/removed), other files, ties, owner's acceptance fixture (new collection, LM358N committed, two parts not) | unit + slow real git | `... -n 0 tests/test_pending.py --full` | Wave 0 |
| GIT-01 | Commit Changes window: ticks, message rebuild/`Write Message Again`, gate reasons, untick-to-enable, `no_identity`, Enter never commits, empty state | offscreen | `... -n 0 tests/test_commit_changes_dialog.py` | Wave 0 |
| GIT-01 | generalised panel/probe: pending plan skips per-file HEAD compares; branch/head on unavailable probes | unit | `... -n 0 tests/test_commit_step.py tests/test_commit_panel.py` | exists (extend) |
| GIT-02 | `Commit Changes (n)` visibility, count, geometry of neighbours, busy gating with `_act_commit_changes` | offscreen | `... -n 0 tests/test_main_window_commit_button.py` | Wave 0 |
| GIT-02/menu | Git menu layout, mnemonics, `Ctrl+Shift+C`, tips and rules 1-11, Push/Pull texts | offscreen | `... -n 0 tests/test_menu_regroup.py tests/test_git_menu.py` | exists / Wave 0 |
| GIT-03 | `classify` table (each A3 row with canned text), porcelain parsing, address validation, credential stripping, env/argv policy (no `credential.helper`, askpass cleared, https only) | unit | `... -n 0 tests/test_gitsync.py` | Wave 0 |
| GIT-03 | Check Remote, Push (new branch, fast, rejected, up to date) against a bare repo | slow real git | `... -n 0 tests/test_gitsync_git.py --full` | Wave 0 |
| GIT-03 | Pull: fast-forward, combine, same-file refusal, case collision, directory rename, staged/untracked in the way, locked-file restore, no common history | slow real git | `... -n 0 tests/test_gitsync_pull.py --full` | Wave 0 |
| GIT-03 | Remote window + step window (form checks, Remove page default, Cancel, one surface, no secret in any label/log) | offscreen | `... -n 0 tests/test_remote_dialog.py tests/test_git_step_dialog.py` | Wave 0 |
| GIT-04 | identity read/write, four source phrases, global isolation assertion, scratch-root disables the tick | unit + slow | `... -n 0 tests/test_gitconfig.py --full` | Wave 0 |
| GIT-04 | history: order, 500 cap, merge commit files, unborn, windows | unit + offscreen | `... -n 0 tests/test_history.py` | Wave 0 |
| PART-02 | text delete byte-exactness (LF/CRLF, first/middle/last/only), extends refusal, users index, freshness recheck, applier delete + rollback + backup | unit | `... -n 0 tests/test_delete_part.py tests/test_usage.py tests/test_install_apply.py` | Wave 0 / extend |
| PART-02 | question dialog defaults (Keep Part), result window, commit message, emptied library hint, context menu only on Custom part rows | offscreen | `... -n 0 tests/test_delete_part_dialog.py tests/test_library_table_widget.py` | Wave 0 / extend |
| PART-01 | replace plan: differences, keep mine via overrides, removed/kept lists, rename beside, identical = no-op, MPN differs refuses, no `Nothing to install` anywhere | unit | `... -n 0 tests/test_replace_plan.py` | Wave 0 |
| PART-01 | import dialog replace view, `Replace Part`, failure dialog, result banner, commit message | offscreen | `... -n 0 tests/test_import_dialog_replace.py` | Wave 0 |
| nits | one counts helper; selftest pin; branch line cases; identity sentence identical in step, precheck and strip; 9b scan for banned words | unit | `... -n 0 tests/test_counts.py tests/test_plain_language.py` | Wave 0 |
| layering | `gitsync` in NETWORK_MODULES; commit path cannot reach it; subcommand sets exact | unit | `... -n 0 tests/test_catalog_layering.py tests/test_layering.py tests/test_gitops.py` | exists (extend) |

### Sampling Rate
- **Per task commit:** the one or two modules the task touches with `-n 0`.
- **Per wave merge:** the bare quick run (`env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider`, about 90 s).
- **Phase gate:** `env/Scripts/python.exe -m pytest --full` green, `scripts/check_skip_budget.py`, `scripts/prepublish_scan.py --tree --history`, one local `scripts/build_installer.py` (selftest pin), then the owner hand test before `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `tests/test_pending.py`, `tests/test_commit_changes_dialog.py`, `tests/test_main_window_commit_button.py`, `tests/test_git_menu.py` (GIT-01, GIT-02)
- [ ] `tests/test_gitsync.py`, `tests/test_gitsync_git.py`, `tests/test_gitsync_pull.py`, `tests/test_remote_dialog.py`, `tests/test_git_step_dialog.py` (GIT-03)
- [ ] `tests/test_gitconfig.py`, `tests/test_history.py` (GIT-04)
- [ ] `tests/test_usage.py`, `tests/test_delete_part.py`, `tests/test_delete_part_dialog.py`, `tests/test_replace_plan.py`, `tests/test_import_dialog_replace.py` (PART-01/02)
- [ ] `tests/test_counts.py`, `tests/test_plain_language.py` (nits, UI-SPEC offscreen check 12)
- [ ] Shared fixtures: an unborn "new collection" repository builder (extend `tests/gitfixtures.py`; `make_superproject`, `advance_remote_main`, `commit_file`, `write_hook` already exist), a bare-remote helper with `allow_file`, a canned-output table for `classify`, a file-lock helper for the restore test (Windows `CreateFileW` with share mode, as used in this research)
- [ ] Framework install: none (already in `requirements-dev.txt`)

## Security Domain

`security_enforcement` is on (`.planning/config.json`: `security_enforcement: true`, `security_asvs_level: 1`, `security_block_on: "high"`).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no (delegated) | The app never handles a secret; Git for Windows' credential helper does (D-06). Controls: no password/token field, strip userinfo, clear askpass |
| V3 Session Management | no | — |
| V4 Access Control | partly | Writes only inside `Custom/`: containment by `resolve().is_relative_to`, link/junction refusal, `Custom`-only delete/replace |
| V5 Input Validation | yes | Remote address (https regex + `urlsplit`), name/email, commit message (`-F` temp file, `sanitize_line`), part and file names resolved only against exact directory listings |
| V6 Cryptography | no | TLS is git's (`http.sslVerify` default true; never set `sslVerify=false`) |
| V7 Error handling and logging | yes | Every output line through `strip_userinfo`; strip `GCM_TRACE*`; no secret in a dialog, tooltip or log |
| V12 Files and resources | yes | No path built from untrusted text; delete only files the plan lists; backup before delete; caps on parsed file size/nodes (existing `MAX_KICAD_TEXT_*`) |
| V14 Configuration | yes | Hardened `-c` table for network calls; allow-lists for subcommands; `protocol.allow=never` |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Argument injection through the remote address (`--upload-pack=...`, leading `-`) | Tampering / EoP | Accept only `^https://<host>/<path>$` with host `[A-Za-z0-9.-]+(:\d+)?`, path `[A-Za-z0-9._~/-]+`, no query/fragment/userinfo/whitespace/control chars; pass the URL after `--` or as a config value; argv list, never a shell |
| Credentials typed into the address (`https://user:token@host/...`) | Info disclosure | Refuse and never store; strip from display, tooltip, logs and git output (`strip_userinfo`) |
| Secret leakage through GCM/git tracing in the Show box | Info disclosure | Drop `GCM_TRACE*` and all `GIT_*` from the environment; never pass `-v` |
| User's askpass helper shows a password dialog under the app's name | Spoofing | `core.askPass=` and `GIT_ASKPASS=` |
| Transport smuggling (`ext::`, `file://`, ssh) via a remote set by another tool | EoP | Validate before running; `protocol.allow=never` + `protocol.https.allow=always` (verified) |
| Hostile repository config (`core.fsmonitor`, `credential.helper=!cmd`, hooks) in an untrusted `Custom/.git` | EoP | Pass `core.fsmonitor=false`; residual risk for `credential.helper`/hooks is shared with every existing git call (accepted, Open Question 5) |
| Pulled content: path escape / reserved Windows names / symlinks | Tampering | Git's own `core.protectNTFS` (default on) and `core.symlinks=false` on Windows; the app then reads only through `Custom/` listings |
| Pulled `.gitattributes` / `.lfsconfig` triggering a filter or another server | EoP / SSRF | `GIT_LFS_SKIP_SMUDGE=1`; refuse a fetched tip whose `.gitattributes` mentions `filter=lfs` (optional guard) |
| Pulled submodules | EoP | `--no-recurse-submodules`, `submodule.recurse=false` |
| Deleting through a link or outside `Custom` | Tampering / DoS | `resolve().is_relative_to(custom)` + `_link_on_path` refusal; delete only ops built from exact listings; backups first |
| Traversal via link text (`Atomic_Footprints:..\..\x`) in a hostile symbol file | Tampering | Never join link text; look the name up in `os.listdir` of the `.pretty` / `3DModels` folder (as `commit_gate._custom_model_names`) |
| Commit message / name / email carrying newlines, `<`, `>`, NUL | Tampering | Validate (UI-SPEC section 6); message via `-F` file; `sanitize_line` for names in generated text |
| TOCTOU between plan and write (files changed, users appeared) | Tampering | Hash re-check in `_preflight`/`_still_fresh`; users re-check before the backup; Pull re-checks clean paths right before apply |
| Half-applied Pull on a locked file | Tampering | Restore affected paths from HEAD (verified A4) |
| Unbounded output (huge history, status, file lists) | DoS | 500 commits, 200 files, line caps in the Show box, size/node caps on parsing |
| Leaking an account-wide Git identity change from tests or rehearsals | Tampering | `HOME` redirect in tests + guard; scratch-root disables the global write |

## Sources

### Primary (HIGH confidence)
- This repository, read in full or in the cited ranges this session: `kicad_lib_manager/gitops.py`, `catalog/gitnet.py`, `procs.py`, `changes.py`, `importer/commit_plan.py`, `commit_step.py`, `commit_gate.py`, `applier.py`, `plan.py`, `planner.py` (ranges), `form.py` (range), `verify.py` (range), `migration/applier.py`, `migration/plan.py`, `migration/commitplan.py`, `migration/precheck.py`, `widgets/commit_panel.py`, `import_dialog.py` (ranges), `library_table.py` (range), `background.py`, `main_window.py` (ranges), `kicad_files.py` (ranges), `sexpr.py`, `models.py`, `selftest.py`, `tests/conftest.py`, `tests/gitfixtures.py`, `tests/test_gitops.py`, `tests/test_layering.py`, `tests/test_catalog_layering.py`, `tests/test_menu_regroup.py`, `tests/menu_helpers.py`, `.planning/phases/22-correcting-parts-and-git/22-CONTEXT.md`, `22-UI-SPEC.md`, `.planning/REQUIREMENTS.md`, `CLAUDE.md`.
- Experiments (Git 2.56.1.windows.1, GCM 2.9.1, scratch repositories and a loopback HTTP server with the system and global git config disabled; no sign-in triggered, no remote contacted): push rejection and porcelain forms; 401/403/404/500, DNS and connection-refused texts; `core.askPass` vs `GIT_ASKPASS`; transport refusal texts; unrelated histories; empty remote; fetch with explicit refspec; disjoint merge; directory-rename conflict and its fix; case-collision overwrite; staged-file refusal; locked-file half-write and path-limited restore; temp-index partial commit under `core.autocrlf=true`; unborn-repository reads; identity reads and `--local` in a submodule; `log`/`diff-tree` for History and merge commits; byte-exact symbol deletion; per-call cost of `cat-file --filters`.

### Secondary (MEDIUM confidence)
- [Git Credential Manager environment variables](https://raw.githubusercontent.com/git-ecosystem/git-credential-manager/main/docs/environment.md) and [configuration](https://raw.githubusercontent.com/git-ecosystem/git-credential-manager/main/docs/configuration.md): `GCM_INTERACTIVE`/`credential.interactive`, `GCM_GUI_PROMPT`/`credential.guiPrompt`, `GCM_TRACE`, GitHub auth modes.
- [About protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches): `remote: error: GH006: Protected branch update failed for refs/heads/main.`
- [About large files on GitHub](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github): 50 MiB warning, 100 MiB block.
- [Blocking command line pushes that expose your personal email address](https://docs.github.com/en/account-and-profile/how-tos/email-preferences/blocking-command-line-pushes-that-expose-your-personal-email-address): checks the most recent commit.

### Tertiary (LOW confidence)
- [dev.to: "Git error: Your push would publish a private email address"](https://dev.to/techielass/git-error-your-push-would-publish-a-private-email-address-2ifg) and search results naming `GH007`: the message phrase; the `remote: error: GH007:` prefix is not confirmed (A3).

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - no new dependency; versions read or run.
- Architecture: HIGH - every reused function read; new modules follow existing layering tests.
- Pitfalls: HIGH - most reproduced by experiment.
- Network sign-in under the installed app: MEDIUM - documentation only (A1).

**Research date:** 2026-12-07
**Valid until:** 2027-01-06 (30 days; git and GCM behaviour is stable, GitHub error prose can change)
