# Phase 22: Correcting Parts and Git - Context

**Gathered:** 2026-12-07
**Status:** Ready for planning

<domain>
## Phase Boundary

A wrongly added part can be corrected inside the app, and the `Custom` git repository can be handled without a terminal:

- a new **Git** menu: Commit Changes... (every uncommitted file of `Custom`, also files left from earlier imports), Remote..., Check Remote, Push, Pull, History..., Git Name and Email...;
- Import Part can replace a part that is already installed;
- a part can be deleted from its library;
- the hand-test nits: count wording, the branch line of a new collection, the "git does not know who you are" message.

The phase works on the user's own libraries in `Custom/` only. Catalog libraries (`ThirdParty/`), Würth Elektronik and KiCad's add-ons are never changed by it. It is built before the v3.0.0 release: plan 21-15 runs after it.

</domain>

<decisions>
## Implementation Decisions

### Commit Changes window
- **D-01:** Commit Changes... lists what is not committed in `Custom` **by part**. There is one row per part added, changed or removed, with its library and its files under it. Each row has a tick. Files that belong to no part (README, .gitignore, .gitkeep and other starter files of a new collection) sit in their own ticked group. The user can commit only some parts.
- **D-02:** The atomic rule blocks the commit, as in the import's Commit step. A ticked part that fails is named with its reasons, and unticking it lets the others be committed. The existing commit gate is reused; no second rule.
- **D-03:** Besides the Git menu item, the action bar (beside Rescan) shows a **Commit Changes (n)** button, where n is the number of parts not committed. It is shown only when something in `Custom` is not committed, so a part skipped at import is never forgotten. It opens the same window.
- **D-04:** The proposed message is built from the ticked parts. The subject reads like `Add LM324N, MCP1703T-1202E_CB` or `Add 2 parts, remove 1`, followed by one line per part with its library. It is editable before Commit. Single-import messages keep today's format.

### Remote, Push and Pull
- **D-05:** The remote is set up by **pasting its https address** in Git > Remote... (`origin` of `Custom`), with a link to GitHub's page for creating an empty repository. The window can also change or remove the remote. The app does not create repositories. — **Reversibility:** reversible
- **D-06:** Push and Pull use **Git's own sign-in**: Git for Windows' credential manager opens the browser once and remembers it. The app never asks for, sees, stores or logs a password or token, and strips credentials from any address it shows or logs.
- **D-07:** Pull takes **only clean updates**. It applies the remote's commits when yours can follow them simply (a fast-forward, or both sides changed different files with no overlap). When both sides changed the same file it changes nothing and says so in plain words; it never leaves a merge conflict inside KiCad files.
- **D-08:** Nothing goes on the network by itself. **Git > Check Remote** asks the remote, and the menu then shows `Push (2 commits)` / `Pull (1 commit)`. There is no check at start.

### Replace a part
- **D-09:** When Import Part finds that the part is already installed, the window offers **Replace the installed part** instead of stopping with "Nothing to install: this part is already in ...". It shows the installed part next to the new one: the pins, footprint, 3D model and fields that differ. Install then replaces it.
- **D-10:** A replace changes the symbol, the footprint and the 3D model. When another part still uses the old footprint (or 3D model), that part keeps it and the new one is added beside it.
- **D-11:** An old footprint or 3D model that no part uses any more after the replace is **deleted in the same step**, and listed before the user confirms. Git keeps the old version in its history.
- **D-12:** Fields that differ are listed and the new package's values are used, unless the user ticks **keep mine** for a field (for example a Description corrected by hand in KiCad).

### Delete a part
- **D-13:** Deleting starts from a right-click on the part in the Symbols tree > **Delete Part...**, and from a Libraries menu item for the selected part. It is offered for parts of `Custom` only, one part at a time.
- **D-14:** The question lists everything that goes: the symbol, and its footprint and 3D model when no other part uses them. Files another part still uses stay, and those parts are named. It also says that parts placed from this library in KiCad projects will show a missing symbol. **Keep Part** is the default button and the answer of Esc. — **Reversibility:** reversible (files are backed up first; git history keeps committed parts)
- **D-15:** Deleting the last part of a library deletes the empty library file too. The next Generate Tables drops its row from the project's library lists, as TBL-05 already does for a library that left the collection.
- **D-16:** The result of a delete or replace offers the same Commit step as an import (message `Remove LM324N from Atomic_Amplifier_Operational` / `Replace ...`). If it is skipped, the Commit Changes (n) button reminds the user.

### Undo a commit (added 2026-12-09, after the first hand test)
- **D-17:** Git > History... gets **Undo This Commit**. The owner deleted a part, committed, and tried Pull to get it back; they asked for the undo in v3.0.0. An undo adds one new commit that gives the files of the chosen commit their earlier version again. No commit is ever removed or changed. It works on whole files and only while no later commit changed them, so two versions of a library file are never mixed (D-07); otherwise it says which files and what to do. It is asked first, and **Keep Commit** is the default. It replaces "No checkout, revert or reset" of the History item below: there is still no checkout and no reset. — **Reversibility:** reversible (an undo can be undone)

### Claude's Discretion
- **Git menu placement and items:** a new top-level menu **Git** between Libraries and KiCad (it extends Phase 19's D-01 menu bar; the owner asked for a menu to control Git). Order: Commit Changes..., separator, Check Remote, Push, Pull, Remote..., separator, History..., Git Name and Email.... Pick a free shortcut for Commit Changes... only; every existing shortcut stays (MENU-03).
- **History...:** a read-only list of `Custom`'s commits (date, message, files of the selected commit). No checkout or reset; the undo of one commit is D-17.
- **Git Name and Email...:** shows the name and email Git uses for `Custom`, and where they come from. It writes them for this `Custom` repository only by default, with an option to set them for all repositories of the Windows account. An existing global identity is never overwritten without that option.
- **Two parts in one library file:** a commit should contain exactly the ticked parts. When the changes of two parts cannot be separated in one `.kicad_sym` safely, they are ticked together and the window says why.
- **Parent repository:** the existing "Also commit the Custom ref in the parent repo" option applies in Commit Changes as in the import, with the same rules.
- **Safety:** replace and delete follow the project rules: preview first, the same transaction and backup approach as the importer, refusals while a scan runs or another window works on the collection, and the wrong-checkout rule (D-26).
- **Nits:**
  - counts in the number's form ("1 symbol library, 1 footprint library") in the main window, the catalog texts and the selftest's pinned line;
  - the branch line shows the branch of a new repository with no commit yet instead of "not available";
  - the "git does not know who you are" message names Git > Git Name and Email....

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Origin and scope
- `.planning/ROADMAP.md` (Phase 22) — goal, origin and the order with plan 21-15
- `.planning/REQUIREMENTS.md` (GIT and PART groups) — the requirements of this phase
- `.planning/phases/21-windows-installer-and-release/21-14-SUMMARY.md` ("Owner hand test") — the hand test that found the gaps

### Decisions that constrain this phase
- `.planning/phases/19-*/19-CONTEXT.md` (D-01 to D-08) — the menu bar layout and the unchanged shortcuts; the Git menu extends it
- `.planning/phases/21-windows-installer-and-release/21-CONTEXT.md` (D-04, D-09) — Git missing at start, no console windows
- `CLAUDE.md` — the GUI behaviour sections (Action bar, Import Result view, Dialogs, Wrong checkout), the atomic rule and the User Guide / docs to update with the new menu

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `kicad_lib_manager/importer/commit_plan.py`, `commit_step.py`, `commit_gate.py` and `widgets/commit_panel.py`: the import's Commit step (files to commit, message, branch line, atomic gate, parent option). Commit Changes should generalise these, not fork them.
- `kicad_lib_manager/gitops.py`: local git calls (`status_entries`, `commit_paths`, `log_range`, `upstream_ahead`, `identity_known`, `current_branch`). Its environment sets `GIT_TERMINAL_PROMPT=0`.
- `kicad_lib_manager/catalog/gitnet.py`: the hardened network runner of the catalog. It clears credential helpers (`credential.helper=`, `GCM_INTERACTIVE=Never`), so it cannot be used as it is for Push and Pull, which need Git's own sign-in (D-06). Research must decide the runner for authenticated pushes and pulls.
- `kicad_lib_manager/importer/form.py` (`Nothing to install: this part is already in ...`) and the planner: where a replace branches off.
- `kicad_lib_manager/importer/migration/`: a transaction over several libraries that already deletes files and rewrites symbols with backups; a model for replace and delete.
- `kicad_lib_manager/importer/footprint_index.py` and the scan result: which parts use a footprint or 3D model.
- `kicad_lib_manager/widgets/library_table.py`: the Symbols tree, with part rows under their library and the right-click menu (Delete Part...).

### Established Patterns
- Long work runs off the GUI thread; every refusal of an action the user started shows one dialog through `MainWindow._notify` and one log line.
- Writes are planned, shown and backed up before they happen; KiCad files are written atomically.
- Plain-language UI: no raw git or field jargon in user-facing text.

### Integration Points
- The menu bar and the action bar of `main_window.py` (Git menu, Commit Changes (n) button).
- The import window (replace view) and its result view (commit after replace).
- The rescan of `Custom` after a replace or delete.

</code_context>

<specifics>
## Specific Ideas

- The owner's hand test is the first acceptance case. In a new collection, MCP1703T-1202E_CB and LM324N were imported without committing, after LM358N was committed. The owner must be able to see both as not committed and commit them, and to see that LM358N's commit did not include them.
- The owner tried to import the same part again to correct it and could not; replace must make that the natural way to fix a wrong import.

</specifics>

<deferred>
## Deferred Ideas

- The app creating the GitHub repository for the user (needs a GitHub sign-in inside the app).
- A background check at start for commits to push or pull.
- Deleting several selected parts in one step.
- Typing a token into the app.

### Reviewed Todos (not folded)
- `2026-12-04-remove-library-clears-path-variable.md` and `2026-12-04-set-path-variable-without-asking.md` — catalog path variables, not part editing or Git.

</deferred>

---

*Phase: 22-Correcting Parts and Git*
*Context gathered: 2026-12-07*
