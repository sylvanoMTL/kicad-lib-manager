---
phase: 18-project-local-table-model
verified: 2026-12-02T12:00:00Z
status: gaps_found
score: 4/9 must-haves verified
covered_files:
  - .planning/phases/18-project-local-table-model/18-01-PLAN.md
  - .planning/phases/18-project-local-table-model/18-01-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-02-PLAN.md
  - .planning/phases/18-project-local-table-model/18-02-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-03-PLAN.md
  - .planning/phases/18-project-local-table-model/18-03-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-04-PLAN.md
  - .planning/phases/18-project-local-table-model/18-04-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-05-PLAN.md
  - .planning/phases/18-project-local-table-model/18-05-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-06-PLAN.md
  - .planning/phases/18-project-local-table-model/18-06-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-07-PLAN.md
  - .planning/phases/18-project-local-table-model/18-07-SUMMARY.md
  - .planning/phases/18-project-local-table-model/18-08-PLAN.md
  - .planning/phases/18-project-local-table-model/18-08-SUMMARY.md
  - kicad_lib_manager/kicad_project.py
  - kicad_lib_manager/library_scanner.py
  - kicad_lib_manager/main_window.py
  - kicad_lib_manager/table_generator.py
  - kicad_lib_manager/widgets/backup_dialog.py
  - kicad_lib_manager/widgets/help_dialog.py
  - kicad_lib_manager/widgets/migration_dialog.py
  - kicad_lib_manager/widgets/project_picker.py
covered_digest: "v4:sha256:28ae047eb426ecdf1c2ce72e9d9371f3aa499e7a120dc8a7fec9fb0b4f3a5a1d"
behavior_unverified: 0
overrides_applied: 0
re_verification: false
gaps:
  - truth: "The project Generate Tables writes into is the project the user picked, and the ticks written are the ticks of that project (D-07, goal: 'the KiCad project the user picked')"
    status: failed
    reason: "CR-01 (critical). _on_generate resolves the box text fresh with check_write(self._dest_text(), ...) and writes into that project, but the ticks follow a project only through _on_dest_changed (editingFinished / textActivated). Ctrl+G is a window shortcut and leaves the focus in the line edit, so 'paste project B's folder, press Ctrl+G' writes project A's ticks into B's lists and removes every managed row of B that A had unticked. _remember_project then marks B as consistent (_ticks_for), so a later confirm of B does not re-read. The same window exists while the background resolve of B is still pending. Confirmed by reading main_window.py lines 3049-3116 and 3187-3190: _on_generate has no comparison of the resolved project file against self._ticks_for. Not run in the GUI."
    artifacts:
      - path: "kicad_lib_manager/main_window.py"
        issue: "_on_generate (3049-3116) never makes sure the ticks belong to check.state.file; _ticks_for is only set, never compared, before the write"
    missing:
      - "In _on_generate, after check_write, when self._ticks_for is not None and the normalised project file differs from it: read the ticks of the resolved project (_read_ticks_for / _apply_project_ticks + _populate_tree), log that they were read, and stop without writing so the user can check them (or refuse while a background project resolve is pending)"
      - "A test that types project B's folder, presses Ctrl+G without confirming, and asserts B's lists are not written with A's ticks"
  - truth: "A pending tick read (_ticks_pending) is consumed whichever worker ends, and never fires at an unrelated later Rescan (WR-01)"
    status: failed
    reason: "_read_ticks_for sets _ticks_pending when self._worker is not None, which includes the per-library rescan worker and a scan that ends in _on_scan_error. Only _on_scan_finished (line ~1896) consumes the flag, and it is not cleared when the box moves to a non-project. The trees can stay on project A's ticks while B is in the box (feeds CR-01), and a later Rescan can replace the user's own ticks with B's, against 'Rescan keeps the ticks you set'."
    artifacts:
      - path: "kicad_lib_manager/main_window.py"
        issue: "_ticks_pending set at 2116, consumed only at 1896/2054; not consumed by LibraryRescanWorker end or _on_scan_error; not cleared in _on_project_resolved / _on_project_failed for a non-project"
    missing:
      - "Consume the flag in _finish_scan (every worker ends in it) and clear it when the resolved state is not a project"
  - truth: "The off-thread project check stays off the GUI thread: no synchronous disk access in the box handlers (WR-02) and the 'Existing ... table found' lines are logged once, only for a real project (finding 6a)"
    status: failed
    reason: "Owner finding 6a still present: _on_dest_changed and _use_destination call _log_existing_tables(self._dest_path()) first (main_window.py 3184, 3189, also _on_rescan 3129). It logs for any existing directory, including KiCad's global settings folder, so typing the global folder logs 'Existing sym-lib-table found at <folder> (313 entries, 242 managed) - external entries will be preserved on generate', twice per list (editingFinished plus textActivated), which is misleading because Generate never writes there. It also does dest.is_dir() and parses both lists on the GUI thread, so a dead network drive freezes the window before the background check starts (WR-02). _use_destination additionally calls kicad_project.resolve synchronously, and _remember_project -> remembered_projects resolves up to 10 recent entries synchronously."
    artifacts:
      - path: "kicad_lib_manager/main_window.py"
        issue: "_log_existing_tables (1597-1613) called from _on_dest_changed, _use_destination, _on_rescan before and without the resolved project state; _use_destination (3171-3185) resolves synchronously"
    missing:
      - "Move the 'Existing ... found' logging into _on_project_resolved, for a PROJECT state only, once per answer"
      - "Resolve a Browse pick through _resolve_project; resolve the recent list off the GUI thread or keep a check_exists=False shortcut and prune afterwards"
  - truth: "Generate Tables and Ctrl+G are DISABLED while line A shows an unusable folder (KiCad's global settings folder, no .kicad_pro, several .kicad_pro, folder missing), with the amber sentence as tooltip (owner decision 6b)"
    status: failed
    reason: "_refresh_generate_controls (main_window.py 1667-1684) disables the two controls only for a blank box, a running scan or a catalog job; its docstring says 'disabled while the box holds nothing'. A resolved unusable state never reaches it, so Generate stays enabled and only refuses on press (owner step 6)."
    artifacts:
      - path: "kicad_lib_manager/main_window.py"
        issue: "_refresh_generate_controls has no term for self._project.kind != PROJECT and is not called from _on_project_resolved with the unusable state's text as tooltip"
    missing:
      - "Disable _generate_btn and _act_generate when the resolved state is not a project (and while its check is pending, to be decided), tooltip and status tip = the amber line A sentence; keep the catalog-wait text winning"
      - "Update tests, CLAUDE.md and the User Guide (Generate waits for a usable project, not only for a non-blank box)"
  - truth: "Top-of-window layout (owner decision 6c): two stacked group boxes 'Library collection' (folder path, a plain sentence replacing the 'set by --library-root' tag with its warnings inside, Import Part..., Rescan; no Change Folder... button, switching stays in the File menu) and 'KiCad project' (project box, Browse..., Generate Tables; under it the folder, the amber warning, then the muted model line); Select All / Deselect All beside the Symbols heading"
    status: failed
    reason: "Not started. main_window.py still builds the Change Folder... button (_change_folder_btn, lines 936-941), the Select All button in the toolbar (954-956), and no QGroupBox exists in main_window.py. Line A is not directly under the project box."
    artifacts:
      - path: "kicad_lib_manager/main_window.py"
        issue: "toolbar and root row layout unchanged since 18-05"
      - path: "kicad_lib_manager/widgets/library_table.py"
        issue: "no Select All / Deselect All beside the Symbols heading"
    missing:
      - "Two group boxes as decided, Change Folder... removed from the main window (File > Open Library Collection... stays), source tag replaced by a plain sentence, Select All / Deselect All beside the Symbols heading, line A under the project box"
      - "CLAUDE.md, the User Guide and its pictures follow the new layout; tests that find the removed button are updated"
  - truth: "Every refusal or failure of an action the user started, and every 'done, with an important warning' outcome (shadowing, split, wrong checkout, rows removed because a library left the collection, library not in the lists after Install Part), shows a pop-up dialog (log line kept), from every window including those with their own message area; background messages stay log-only (owner decision 6d, finding 9)"
    status: failed
    reason: "Not started. _log_issues (main_window.py 2613-2615) only writes to the log, _generate_stop only logs, and no overridable notify method exists. 'Close this project in KiCad first' (owner step 9) and all other refusals are log-only. The only QMessageBox uses are the existing questions and the About box."
    artifacts:
      - path: "kicad_lib_manager/main_window.py"
        issue: "_generate_stop / _log_issues have no dialog path; no single overridable method for tests to record or to switch the 'done with warning' dialogs off later"
      - path: "kicad_lib_manager/widgets/import_result.py"
        issue: "Install Part refusals and warnings stay in the Library tables row and the log only"
      - path: "kicad_lib_manager/widgets/migration_dialog.py"
        issue: "migration Result view outcome stays in its own message line only"
    missing:
      - "One overridable method on the main window (tests record it, the 'done with warning' kind can be switched off later), called for every user-started refusal or failure and every important-warning outcome, from the main window, import window, migration window and catalog window; background messages stay log-only"
      - "Tests record the dialogs; no test blocks on a real modal box"
  - truth: "Install Part's Library tables row and Generate hint reflect a write that is actually attempted (WR-04)"
    status: failed
    reason: "check_write now runs before the branch on pending.new_library, for every install (main_window.py ~2184-2193). For an install into an existing library no list write is needed, yet with no project picked or the project open in KiCad the row shows the refusal, the log gets an amber line and the import.not_in_tables / generate_hint branch is skipped."
    artifacts:
      - path: "kicad_lib_manager/main_window.py"
        issue: "check_write runs unconditionally before the new_library branch"
    missing:
      - "Run the project check lazily (only when a row must be added or repointed), or at least keep the Generate hint when the refusal is generate.project_open*"
  - truth: "Dead code and small drifts from the review are resolved (WR-03, IN-01..IN-05)"
    status: failed
    reason: "All recorded as deferred in 18-REVIEW-DISPOSITION.md and none fixed (HEAD has only docs commits since caac444). WR-03: _prune_dest_items, _on_dest_existence and _dest_check are production-dead (main_window.py 1451-1506, 568-569) and kept alive only by tests. IN-01: _remember_project runs after a failed Generate (3113). IN-02: write_tables and add_library_entries have no production caller (table_generator.py 531-536, 663-672). IN-03: non-project paths are stored in the 10-slot history (_use_destination else branch). IN-04: _on_setup_chooser only checks the box is non-blank. IN-05: kicad_project.resolve falls back from a missing typed .kicad_pro to the single project in its folder (154-174)."
    artifacts:
      - path: "kicad_lib_manager/main_window.py"
        issue: "WR-03, IN-01, IN-03, IN-04 as described"
      - path: "kicad_lib_manager/table_generator.py"
        issue: "IN-02 wrappers without production caller (decide keep or remove)"
      - path: "kicad_lib_manager/kicad_project.py"
        issue: "IN-05 silent fallback to another project"
    missing:
      - "Delete the dead prune/existence code and rewrite its tests; call _remember_project only when not written.failed; decide on the two wrappers; do not store non-projects in the history; pin action uses the shared project check; a typed missing .kicad_pro returns MISSING"
deferred: []
---

# Phase 18: Project-Local Table Model Verification Report

**Phase Goal:** Generate Tables writes the library tables into the KiCad project the user picked, never into KiCad's global tables, and the user can see which project and which table model apply
**Verified:** 2026-12-02
**Status:** gaps_found
**Re-verification:** No, initial verification

The core of the phase is built and holds: the four roadmap success criteria are met by the code and its tests, and the owner's rehearsal on KiCad 10.0.7 passed on every owner-check truth. The phase is not closed because the picked-project guarantee has one critical hole (CR-01) and the owner has decided on four changes (Generate disabled for an unusable folder, a layout redo, dialogs for refusals and warnings, and the misleading global-folder log lines) that are not started.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Generate Tables writes `sym-lib-table` and `fp-lib-table` into the picked project's folder; KiCad's global tables are unchanged (ROADMAP SC1) | VERIFIED | `_on_generate` goes through `kicad_project.check_write` then `write_project_tables(project.folder, ...)` (main_window.py 3059-3076). `write_project_tables` returns `table.global_folder` for a settings folder (table_generator.py 373). 198 targeted tests passed. Owner step 7, 8 and 12: rows written to the scratch project; real global lists byte-identical before and after (hashes and `fc.exe /b`). |
| 2 | The Destination shows which project it is, warns when the folder has no `.kicad_pro`, keeps recent projects (ROADMAP SC2) | VERIFIED | `_resolve_project` runs off the GUI thread with a newest-answer guard; line A, line B (`_MODEL_LINE_TEXT`) and the recent list of up to 10 `.kicad_pro` paths exist and are tested in `tests/test_main_window_project.py`; owner steps 4, 5, 6. Layout is a separate gap. |
| 3 | After a library leaves the collection, the next Generate drops it from the project's tables and the log names it (ROADMAP SC3, TBL-05) | VERIFIED | `table.removed_gone` warning and `table.removed_unticked` info in `write_project_tables` (table_generator.py 404, 412); covered in `tests/test_write_tables.py` and `tests/test_table_merge.py` (passing). |
| 4 | Generate states the table model, the User Guide explains it, and the app warns when KiCad's global tables also list a managed library (ROADMAP SC4, TBL-06, TBL-07) | VERIFIED | Line B text and tooltip (main_window.py 183-184, 1025-1028); User Guide section in help_dialog.py 326-395 (project-local model, shadowing, stale lock); `shadow_issue` / `shadowed_names` in kicad_project.py 363-378 read every version folder and never write; owner step 7 saw the amber shadowing line. |
| 5 | The project written is the project picked, with its own ticks (D-07) | FAILED | CR-01, see gaps. |
| 6 | Generate and Ctrl+G are disabled while line A shows an unusable folder | FAILED | `_refresh_generate_controls` tests only blank, scan and catalog (main_window.py 1676-1684). |
| 7 | No misleading or duplicated "Existing ... found" lines; no GUI-thread disk access in the box handlers | FAILED | `_log_existing_tables` unguarded and called on every box event (finding 6a, WR-02). |
| 8 | Top-of-window layout as the owner decided | FAILED | `_change_folder_btn` still built, no group boxes. |
| 9 | Refusals and important-warning outcomes show a dialog | FAILED | No dialog path; `_log_issues` log-only. |

**Score:** 4/9 truths verified (0 present, behavior-unverified). Truths 5-9 are the owner-recorded and review-recorded gap inputs; truths 1-4 are the ROADMAP contract.

### Deferred Items

None. Phase 19 (Menu Regroup) will place the library-folder items in menus; the layout redo above removes the Change Folder button and is Phase 18 scope by owner decision. The Settings menu is Phase 19 input and is not a Phase 18 gap.

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `kicad_lib_manager/kicad_project.py` | shared check, lock judgement, shadow and split issues | VERIFIED | `check_write` 312, `judge_lock` 270, `shadowed_names` 363, `split_issue` 414; IN-05 fallback noted |
| `kicad_lib_manager/table_generator.py` | `write_project_tables`, `add_project_entries`, global-folder guard | VERIFIED | 420, 674, guard at 373; IN-02 unused wrappers |
| `kicad_lib_manager/widgets/project_picker.py` | Browse dialog on `*.kicad_pro` | VERIFIED | used by `_on_browse_dest` |
| `kicad_lib_manager/widgets/help_dialog.py` | User Guide explains the model | VERIFIED | lines 326-395, 624, 977 |
| `kicad_lib_manager/main_window.py` | wiring | PARTIAL | core wired; CR-01, WR-01..04, IN-01, IN-03, IN-04 and the owner decisions open |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `_on_generate` | `check_write` | main_window.py 3059 | WIRED | refusal logged, nothing written |
| `_on_generate` | `write_project_tables` | 3073 | WIRED | project folder only |
| `_on_generate` | `shadow_issue` / `split_issue` | 3081-3101 | WIRED | read-only |
| box change | `_resolve_project` -> `_read_ticks_for` | 3187-3190, 1373-1420 | PARTIAL | not triggered by Ctrl+G (CR-01) |
| `_resolve_project` result | Generate controls | `_refresh_generate_controls` | NOT_WIRED | only the blank-box term |
| refusals | pop-up dialog | none | NOT_WIRED | owner decision 6d |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| line A | `self._project` | background `kicad_project.resolve` | yes | FLOWING |
| written ticks | `lib.selected` | scan result, read-back of the project's lists | yes for a confirmed project | HOLLOW for an unconfirmed typed project (CR-01) |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Project check, writers, merge, table tests | `env/Scripts/python.exe -m pytest tests/test_kicad_project.py tests/test_main_window_project.py tests/test_write_tables.py tests/test_table_merge.py tests/test_table_add_entries.py -n 0 -q -p no:cacheprovider` | 198 passed, 1 skipped (symlink privilege) | PASS |
| Full gate (not rerun) | 18-08 Task 1 at caac444 | 6349 passed, 5 skipped; only docs commits since | PASS (carried) |

### Probe Execution

No probes declared. Step 7c skipped.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| TBL-03 | 18-01, 18-02, 18-03, 18-06, 18-08 | project-local tables, never global | SATISFIED for the confirmed-project path; CR-01 open for the unconfirmed typed project | truths 1 and 5 |
| TBL-04 | 18-04, 18-05, 18-07, 18-08 | Destination shows the project, warns, keeps recents | SATISFIED in behavior; layout (6c), Generate disabling (6b) and IN-03 open | truth 2, 6, 8 |
| TBL-05 | 18-01 | removed library drops out and is logged | SATISFIED | truth 3 |
| TBL-06 | 18-01, 18-04, 18-05, 18-07, 18-08 | table model stated at Generate and in the User Guide | SATISFIED in content; refusal dialogs (6d) open | truths 4, 9 |
| TBL-07 | 18-01, 18-06, 18-08 | warn when global tables also list a managed library | SATISFIED | truth 4 |

All five IDs (TBL-03 to TBL-07) are claimed by at least one plan and mapped in REQUIREMENTS.md; no orphaned requirement.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| kicad_lib_manager/main_window.py | 3049-3116 | ticks of project A written into project B (CR-01) | BLOCKER | wrong rows removed from the picked project |
| kicad_lib_manager/main_window.py | 1597-1613, 3184, 3189 | unguarded GUI-thread table log, duplicates | WARNING | misleading lines, possible freeze |
| kicad_lib_manager/main_window.py | 1451-1506 | production-dead prune code (WR-03) | WARNING | false confidence in tests |
| kicad_lib_manager/main_window.py | 2105-2119 | `_ticks_pending` never consumed on some paths (WR-01) | WARNING | stale ticks |
| kicad_lib_manager/main_window.py | 2184-2193 | refusal for a write not attempted (WR-04) | WARNING | lost hint |
| TBD/FIXME/XXX debt markers | all covered files | none found without reference | | |

### Human Verification Required

None open. The owner-check truths (KiCad 10 uses the project's rows over a global row, an open project refuses Generate, a stale lock does not block, real global lists unchanged) PASSED in plan 18-08 and are not gaps.

### Gaps Summary

Phase goal is mostly achieved but not closed. Core behavior (project-local write, refusal of KiCad's global folder, removal, shadow warning, model line, User Guide) is in the code, tested and confirmed by the owner on KiCad 10. Gaps for `/gsd-plan-phase 18 --gaps`, grouped by concern:

1. **Picked-project integrity (blocker):** CR-01 plus WR-01. Same root cause: the ticks and the written project can drift apart. Fix together in `_on_generate`, `_finish_scan` and `_on_project_resolved`.
2. **Box handlers off the GUI thread and honest logging:** finding 6a and WR-02, one fix (move the "Existing ... found" log into `_on_project_resolved`, project state only), then IN-03 and WR-03 in the same area.
3. **Generate availability:** owner decision 6b (disable for an unusable folder, tooltip = the amber sentence).
4. **Layout redo:** owner decision 6c.
5. **Dialogs:** owner decision 6d and finding 9, through one overridable method, touching the main, import, migration and catalog windows; WR-04 touches the Install Part row and should be planned with it.
6. **Small review items:** IN-01, IN-02, IN-04, IN-05.

Suggested order: 1 first (correctness), then 2 and 3 (same state-driven wiring), then 4 and 5 (UI), with docs and tests in each plan.

---

_Verified: 2026-12-02_
_Verifier: Claude (gsd-verifier)_
