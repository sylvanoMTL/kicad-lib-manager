---
phase: 17-library-catalog
reviewed: 2026-12-01T12:00:00Z
depth: standard
files_reviewed: 111
files_reviewed_list:
  - CLAUDE.md
  - README.md
  - kicad_lib_manager.py
  - kicad_lib_manager/catalog/__init__.py
  - kicad_lib_manager/catalog/addons.py
  - kicad_lib_manager/catalog/curated.py
  - kicad_lib_manager/catalog/githubapi.py
  - kicad_lib_manager/catalog/gitnet.py
  - kicad_lib_manager/catalog/kicad_pcm.py
  - kicad_lib_manager/catalog/licences.py
  - kicad_lib_manager/catalog/manifest.py
  - kicad_lib_manager/catalog/names.py
  - kicad_lib_manager/catalog/ops.py
  - kicad_lib_manager/catalog/pcm_download.py
  - kicad_lib_manager/catalog/pcm_ops.py
  - kicad_lib_manager/catalog/pcm_zip.py
  - kicad_lib_manager/catalog/selection.py
  - kicad_lib_manager/catalog/status.py
  - kicad_lib_manager/catalog/urls.py
  - kicad_lib_manager/catalog/validate.py
  - kicad_lib_manager/collection.py
  - kicad_lib_manager/fsutil.py
  - kicad_lib_manager/importer/package.py
  - kicad_lib_manager/importer/verify.py
  - kicad_lib_manager/kicad_process.py
  - kicad_lib_manager/library_scanner.py
  - kicad_lib_manager/main_window.py
  - kicad_lib_manager/models.py
  - kicad_lib_manager/procs.py
  - kicad_lib_manager/scan_cache.py
  - kicad_lib_manager/settings.py
  - kicad_lib_manager/startup.py
  - kicad_lib_manager/table_generator.py
  - kicad_lib_manager/userdirs.py
  - kicad_lib_manager/widgets/catalog_dialog.py
  - kicad_lib_manager/widgets/catalog_pages.py
  - kicad_lib_manager/widgets/help_dialog.py
  - kicad_lib_manager/widgets/library_table.py
  - kicad_lib_manager/widgets/migration_dialog.py
  - kicad_lib_manager/widgets/refresh_overlay.py
  - scripts/catalog/collection/CLAUDE.md
  - scripts/catalog/collection/README.md
  - scripts/catalog/wurth_to_catalog.py
  - scripts/prepublish_scan.py
  - tests/README.md
  - tests/catalogfixtures.py
  - tests/conftest.py
  - tests/customfixtures.py
  - tests/fixtures/addons/packages.json
  - tests/pcmfixtures.py
  - tests/test_catalog_addons.py
  - tests/test_catalog_curated.py
  - tests/test_catalog_detect_vars.py
  - tests/test_catalog_dialog.py
  - tests/test_catalog_dialog_add.py
  - tests/test_catalog_dialog_geometry.py
  - tests/test_catalog_dialog_kicad.py
  - tests/test_catalog_dialog_update.py
  - tests/test_catalog_githubapi.py
  - tests/test_catalog_gitnet_git.py
  - tests/test_catalog_layering.py
  - tests/test_catalog_licences.py
  - tests/test_catalog_manifest.py
  - tests/test_catalog_names.py
  - tests/test_catalog_ops.py
  - tests/test_catalog_ops_git.py
  - tests/test_catalog_ops_update.py
  - tests/test_catalog_pages.py
  - tests/test_catalog_path_vars.py
  - tests/test_catalog_selection.py
  - tests/test_catalog_status.py
  - tests/test_catalog_tracer.py
  - tests/test_catalog_urls.py
  - tests/test_catalog_validate.py
  - tests/test_catalog_vars.py
  - tests/test_checkout_warning.py
  - tests/test_corpus_audit.py
  - tests/test_docs_split.py
  - tests/test_fsutil.py
  - tests/test_gitnet.py
  - tests/test_help_dialog.py
  - tests/test_importer_layering.py
  - tests/test_install_verify.py
  - tests/test_kicad_pcm.py
  - tests/test_layering.py
  - tests/test_library_table_widget.py
  - tests/test_main_window.py
  - tests/test_main_window_addons.py
  - tests/test_main_window_catalog.py
  - tests/test_main_window_catalog_jobs.py
  - tests/test_main_window_chooser.py
  - tests/test_main_window_import.py
  - tests/test_main_window_migration.py
  - tests/test_main_window_root.py
  - tests/test_migration_dialog.py
  - tests/test_package_zip.py
  - tests/test_pcm_download.py
  - tests/test_pcm_ops.py
  - tests/test_pcm_zip.py
  - tests/test_procs_stream.py
  - tests/test_refresh_overlay.py
  - tests/test_roundtrip_corpus.py
  - tests/test_scan_addons.py
  - tests/test_scan_catalog.py
  - tests/test_scan_source.py
  - tests/test_scanner_issues.py
  - tests/test_scratch_root.py
  - tests/test_startup.py
  - tests/test_table_descriptions.py
  - tests/test_third_party_sources.py
  - tests/test_wurth_to_catalog.py
findings:
  critical: 0
  warning: 7
  info: 10
  total: 17
  necessity: 1
status: issues_found
---

# Phase 17: Code Review Report

**Reviewed:** 2026-12-01
**Depth:** standard
**Files Reviewed:** 111
**Status:** issues_found

## Summary

The application code of the catalog (git side and KiCad way) was read in full for `catalog/*.py`, `procs.py`, `fsutil.py`, `userdirs.py`, `kicad_process.py`, `startup.py`, `refresh_overlay.py` and `scripts/catalog/wurth_to_catalog.py`. The phase's diffs were read for `main_window.py`, `library_scanner.py` (add-on scan, `scan_source`, path variables), `scan_cache.py`, `table_generator.py`, `library_table.py`, `settings.py`, `importer/*` and `migration_dialog.py`, and the job, flow, close and result handling of `widgets/catalog_dialog.py` was read in detail. `widgets/catalog_pages.py` and the tests got a lighter pass (rich-text escaping, tests that cannot fail). The 184 tests of `test_pcm_zip.py`, `test_pcm_ops.py`, `test_pcm_download.py` and `test_kicad_pcm.py` pass.

The threat-model controls the security audit listed (https-only and redirect rules, SHA-256 check while streaming, zip header judging, `.git/config` allow-list, hardened git argv and environment, path variable folder rules) hold up as written, and no injection, traversal, or unsafe-deserialization path was found in them. The findings below are real defects in how those pieces are used or in the code next to them. Seven of them are warnings: a fail-open KiCad-is-closed check, an install and update path that accepts a package with no library folder, missing identifier validation and containment in the KiCad-way Remove, silently ignored undo failures, a stale-PID kill, an incomplete path-variable deny-list, and a state that can wedge the main window after a catalog rescan error. Each of the first three was reproduced with a short probe run against the repository code.

Docs check requested by the caller: the D-34-era sentences are already rewritten. `CLAUDE.md`, `README.md` and `help_dialog.py` no longer say that the catalog never reads KiCad's add-on folder or never touches KiCad's manager; the remaining "never sets `KICAD<n>_3RD_PARTY`" and "never overwrites a table row KiCad's manager wrote" are still true of the code. The only stale text left is a code comment (IN-02).

## Warnings

### WR-01: `kicad_running_strict` answers "KiCad is closed" when the process list command fails

**File:** `kicad_lib_manager/kicad_process.py:28-46`
**Issue:** The function is the fail-closed gate of D-43 (a write into KiCad's add-on folder and `installed_packages.json` must not go ahead when the app cannot tell whether KiCad runs). It only returns `None` when `run_process` raises. `run_process` does not use `check=True`, and the return code and stderr are never looked at. If `tasklist` (or `ps`) starts but fails (access denied, a policy that blocks it, a damaged system), the output is empty or one error line, no name matches, and the function returns `[]`, which every caller reads as "KiCad is closed". Reproduced with a stand-in `run_process` returning return code 1 with empty output and with "ERROR: Access denied": both gave `[]`, not `None`. `tests/test_pcm_ops.py:121` only covers the `OSError` path, so the gap is untested. The consequence is that Add, Update and Remove write KiCad's record while KiCad may be open, and KiCad then overwrites it on exit, leaving folders without a record (or a record without folders).
**Fix:**
```python
result = run_process([...], text=True, errors="replace", timeout=5)
if result.returncode != 0 or not result.stdout.strip():
    return None  # the list could not be read: never "closed"
```
Add tests with a stand-in `run_process` for a non-zero return code and for empty output.

### WR-02: A package zip with no library folder is accepted; Add records a package with nothing in it and Update deletes the installed libraries

**File:** `kicad_lib_manager/catalog/pcm_zip.py:185-186,244`, `kicad_lib_manager/catalog/pcm_ops.py:524-550,765-807`
**Issue:** `inspect_zip` and `extract_checked` return `kinds=()` for a zip whose entries are all "left out" (for example only `metadata.json`, or only folders with other letter case). Nothing refuses that, `stage_install` returns a `Staged` with no kinds, and `apply_install` builds an empty `pairs` list and writes the record. Reproduced: a package of type `library` whose zip holds only `metadata.json` gave `plan refusals: []`, `staged ... kinds ()`, `apply: success catalog.kicad_added`, the identifier written to `installed_packages.json`, and no folder created. For an update the same condition is worse: `apply_update` moves every old `<kind>/<id>` folder aside (`olds`), moves nothing in (`news` is empty), writes the new record, and then deletes the set-aside folders, so the installed libraries are removed and KiCad's record says the new version is installed. The zip is checksum-verified against KiCad's list, so this needs a malformed or oddly built package, but the app would wipe a working install on it and the preview does not say there is nothing to install.
**Fix:** In `extract_checked` (after the checks) or `inspect_zip`, return an `Issue` (for example `catalog.zip_no_library`, text "This package holds no symbols, footprints, 3D models or resources, so nothing was added.") when `not found`. Add a guard in `apply_install` and `apply_update` (`if not staged.kinds: return [...]`) as the second layer, and tests for both.

### WR-03: KiCad-way Remove uses an unvalidated identifier as a path and has no containment check

**File:** `kicad_lib_manager/catalog/pcm_ops.py:867-876,889-942,962-1000`, `kicad_lib_manager/catalog/kicad_pcm.py:313-315,660-687`
**Issue:** `plan_install` and `plan_update` refuse an identifier that does not match `IDENTIFIER_RE` (`_package_refusals`), and `apply_install`/`apply_update` check `_inside_kind`. `plan_remove` and `apply_remove` do neither. `read_installed` accepts any non-empty string as `package.identifier` from `installed_packages.json`, `folder_id` only turns dots into underscores, and `third / kind / folder_id` is then an absolute path when the identifier is an absolute path (a drive-letter path on Windows, a leading slash elsewhere). Reproduced with a record whose identifier is the path of a scratch folder: `plan_remove` returned no refusal and listed that folder eight times (once per kind) as a folder of the package, `size_bytes` counted its files, and `apply_remove` started moving it into the staging folder. It only failed on the second of the eight identical moves and `_undo` put it back, so the real folder survived by accident, not by a check. The file is KiCad's own and under the user's control, so this is defence in depth rather than an attack, but the preview and the code path act on a folder outside KiCad's add-on folder.
**Fix:** In `plan_remove` refuse a record identifier that fails `IDENTIFIER_RE` (reuse `_package_refusals`' check), and in `_package_folders` skip any `third / kind / folder_id` that is not inside `third / kind` (the `_inside_kind` test). Do the same in `kicad_pcm._present` and `library_names`, which also build `third / kind / folder_id` from record data.

### WR-04: Undo failures are ignored by Add and Update, which can leave KiCad's folder and record disagreeing, or lose the installed copy

**File:** `kicad_lib_manager/catalog/pcm_ops.py:456-459,541,545,781,785,789`
**Issue:** `_undo` calls `_try_move` for each step and discards the returned error. `apply_remove` checks whether the folders came back and warns (`NOT_PUT_BACK_TEXT`); `apply_install` and `apply_update` do not. If a file is locked (antivirus, an editor) at the moment of the undo after a failed record write: for Add the new folders stay in KiCad's add-on folder with no record (the next Add is then refused with "KiCad has no record of it"), and for Update the old version sits in `.lib-manager-staging/<id>.<hex>/old-<kind>` while the record still says it is installed. `clean_staging` deletes staging folders older than one hour at the start of the next job, so the old version is then deleted for good and the library shows as "folder missing". The user is told only that the move or the record write failed.
**Fix:** Make `_undo` return the moves that could not be reversed and add a warning issue when any remain (same wording style as `NOT_PUT_BACK_TEXT`, naming the folder). For Update, keep the staged folder out of `clean_staging`'s reach when an undo failed (rename it without the `.<hex>` pattern, or write a marker) so the old version is not deleted automatically.

### WR-05: Killing a process tree by PID without checking the child is still the process that was started

**File:** `kicad_lib_manager/procs.py:57-70,135-145`
**Issue:** `StreamedProcess.kill` calls `kill_tree(self.pid)` unconditionally. On Windows that runs `taskkill /T /F /PID <pid>`, on POSIX `os.killpg(pid, SIGKILL)`. `kill` is reached on cancel and on timeout, including the path where the child has already exited and only a grandchild holds the pipe (`run` waits `_EXIT_GRACE` for that). Process ids are reused quickly, so a cancel or timeout that arrives after the git process has exited can force-kill an unrelated process tree of the same user. The window is small, but the effect (a forced tree kill of an unrelated program) is out of proportion to the guard it lacks.
**Fix:** In `kill`, skip `kill_tree` when `self._proc.poll() is not None`, and on Windows consider a Job Object so the whole tree dies with the handle instead of a PID-based `taskkill`. A test with a fake `popen` whose `poll()` returns 0 should assert `kill_tree` is not called.

### WR-06: Path-variable name rule is a deny-list that misses loader and library variables KiCad would export

**File:** `kicad_lib_manager/catalog/manifest.py:30-51,99-108`, `kicad_lib_manager/catalog/validate.py:70-92,285-291`
**Issue:** The variables the catalog maps come from `${VAR}/...` paths inside a downloaded library's footprint files (`detect_vars`) and are written into KiCad's `environment.vars`, which KiCad exports into its own process. The comment at `manifest.py:43-44` states the aim (a downloaded catalog must not set a name that matters to a program loader), but the rule is a deny-list of about twenty names plus the prefixes `LD_`, `DYLD_`, `PYTHON`. Names such as `SSL_CERT_DIR`, `SSL_CERT_FILE`, `CURL_CA_BUNDLE`, `OPENSSL_CONF`, `OPENSSL_MODULES`, `GIO_EXTRA_MODULES`, `GTK_PATH`, `GST_PLUGIN_PATH`, `QT_PLUGIN_PATH`, `PERL5LIB`, `RUBYLIB`, `NODE_PATH`, `JAVA_TOOL_OPTIONS`, `GIT_*`, `XDG_*` pass `valid_var_name` and `_mappable`, and a repository whose footprints name `${SSL_CERT_DIR}/x.step` with a matching file in the clone gets the variable mapped to a folder of downloaded content. The user is asked before anything is written, which is why this is a warning and not a blocker, but the question shows a variable name and a path, not why a certificate-folder variable is dangerous.
**Fix:** Turn the rule into an allow-list of the shape real 3D-model variables have (for example names ending in `_3DMODEL_DIR`, `_3DMODELS`, `_MODELS`, `_MODEL_DIR`, `_3D_DIR`, `_LIBRARY`, `_LIB`, `_DIR` with a vendor prefix), or at least extend the deny-list with the prefixes `SSL_`, `CURL_`, `OPENSSL_`, `GIT_`, `GIO_`, `GTK_`, `GST_`, `QT_`, `XDG_`, `NODE_`, `PERL`, `RUBY`, `JAVA_`, `JDK_`, `WX`. Keep one copy of the rule (see IN-04) so the fix cannot be applied to one side only.

### WR-07: An exception while following up a catalog job leaves the main window permanently "finishing"

**File:** `kicad_lib_manager/main_window.py:3160-3188,3255-3263,3351-3362`
**Issue:** `_on_catalog_rescanned` calls `_select_catalog_source`, `_share_scan_with_catalog`, `_populate_tree` and `_show_list_page` inside `try/finally`, and the `finally` only calls `_end_refreshing()`. If any of them raises, the exception goes to Qt's slot handler, `self._catalog_followup` stays set, `set_finishing(True)` is never undone, and `_catalog_busy()` stays True. From then on Rescan, Generate Tables, Import and Migrate stay disabled, a folder switch is refused with "the library folder cannot change while the library catalog is working", and `closeEvent` ignores the close because `catalog.is_finishing()` is still True (it sets `_close_after_catalog` and waits for an end that never comes), so the app can only be killed. `_on_catalog_rescan_failed` handles a worker failure but not a failure of the GUI-side steps.
**Fix:** Wrap the follow-up body so every path ends in `_finish_catalog_followup()` (or `_end_catalog_finishing()`), for example:
```python
try:
    ...existing body...
except Exception as e:  # thread-free GUI step: log it, never leave the window finishing
    self._log.log(STEP_FAILED.format(text=f"{type(e).__name__}: {e}"), "error")
    followup.applied = False
finally:
    self._end_refreshing()
    self._finish_catalog_followup()
```

## Info

### IN-01: `_Job.dropped` is written but never read; an abandoned download is left behind

**File:** `kicad_lib_manager/widgets/catalog_dialog.py:339,2207-2208,2792-2805`
**Issue:** `_abandon_flow` sets `job.cancel` and `job.dropped = True` and clears `self._job`. When the worker still returns a finished `Staged` (the cancel arrived after the download completed), `_on_job_result` sees `job is not self._job` and drops the value, so the checked download (up to gigabytes for a git library, or a package folder in KiCad's staging folder) stays on disk until `clean_staging` removes it after an hour at a later start or job. `dropped` is never read, so the flag does nothing.
**Fix:** In `_on_job_result`, when `job.dropped` and the value is a `Staged` (either module), discard it through the matching service; or remove the unused field.

### IN-02: Comment in `validate.py` says the catalog never reads KiCad's add-on folder

**File:** `kicad_lib_manager/catalog/validate.py:37-38`
**Issue:** "the catalog never sets that variable, reads that folder or lists what is in it (CAT-10)" is the D-34-era rule. Since D-38 and D-41 the app reads and lists that folder (`kicad_pcm.library_names`, `library_scanner.scan_addons`) and writes into it. Only "never sets the variable" still holds. The same wording in a comment would mislead the next reader about the CAT-10 boundary.
**Fix:** "the catalog never sets that variable; a library cloned by address sees such models only when KiCad's manager installed the library too".

### IN-03: `os.path.isjunction` is used unguarded in new code, guarded elsewhere

**File:** `kicad_lib_manager/fsutil.py:293`, `kicad_lib_manager/catalog/pcm_ops.py:325,583`
**Issue:** `os.path.isjunction` exists from Python 3.12. `validate.py:144`, `pcm_zip.py:88`, `importer/applier.py:157`, `importer/migration/*` use `getattr(..., None)` guards, which suggests the 3.10 floor of `.claude/CLAUDE.md`, while `README.md` requires 3.14. The new code mixes both rules: on 3.10 or 3.11 `fsutil.remove_tree` and every pcm_ops link check would raise `AttributeError`.
**Fix:** Pick one rule. Either keep the 3.10 floor and use the guarded helper everywhere (one `fsutil.is_link`), or state 3.12 as the minimum and drop the `getattr` guards.

### IN-04: The path-variable rules exist in two copies

**File:** `kicad_lib_manager/catalog/manifest.py:30-51,116-124`, `kicad_lib_manager/catalog/validate.py:67-92,294-300`
**Issue:** `_VAR_RE`, `_KICAD_OWN`, `_APP_OWN`, `_SYSTEM_NAMES`, `_SYSTEM_PREFIXES` and `safe_var_folder`/`_safe_folder` are duplicated because `validate` may not import `manifest` (layering test). Tests pin both to the same cases, so they agree today, but WR-06 shows the rule needs to change in one place. `PCM_PREFIX` is copied the same way.
**Fix:** Move the rule into a small module that both may import (it needs only `re`), and keep the pinning tests as a layering check.

### IN-05: Local variable shadows the module function `folder_id`

**File:** `kicad_lib_manager/catalog/kicad_pcm.py:463`
**Issue:** `_known_documents_folder` assigns `folder_id = _Guid(...)`, which shadows the module-level `folder_id()` inside that function. Harmless today, but a later use of `folder_id(...)` in the function would call a `_Guid`.
**Fix:** Rename the local to `documents_guid`.

### IN-06: KiCad's patch level is taken as 0 when judging `kicad_version`

**File:** `kicad_lib_manager/catalog/kicad_pcm.py:191-194,294,846`
**Issue:** The KiCad version comes from the settings folder name (`10.0`), so every comparison uses `(10, 0, 0)`. A package whose oldest supported version is `10.0.1` is judged "needs a newer KiCad" on a 10.0.3 install, and `kicad_version_max` of `10.0.0` passes on any 10.0.x.
**Fix:** If the real patch level is not available, treat an unknown patch as "compatible" for the minimum (compare only major and minor), and say so in the docstring; or read the installed version from `kicad-cli --version`.

### IN-07: `wurth_to_catalog.py` treats an unreadable process list as "KiCad is not running"

**File:** `scripts/catalog/wurth_to_catalog.py:410-412`
**Issue:** The script uses the non-strict `kicad_running()`, which returns `[]` when the process list cannot be read, while the app's own writers moved to `kicad_running_strict` in this phase. The script moves a git module folder and rewrites the collection's history files; it does not write KiCad's files, but its own checks (`KiCad is not running`, printed in the dry-run report) claim more than it verified.
**Fix:** Use `kicad_running_strict` and refuse with "the process list could not be read" when it returns `None`.

### IN-08: Invisible byte-order-mark character in source

**File:** `kicad_lib_manager/catalog/validate.py:274`
**Issue:** `.lstrip(...)` contains a literal U+FEFF character that is invisible in editors and was flagged by the review tooling's invisible-Unicode scan.
**Fix:** write the character as the escape sequence backslash-u-F-E-F-F in the string literal.

### IN-09: A deselected library's table entry is treated as "moved" to a different library of the same nickname

**File:** `kicad_lib_manager/table_generator.py:236-250`
**Issue:** The move matching pairs an old managed entry that is not generated (its path left the selection) with a generated library of the same nickname at another path. If those are two different libraries that share a nickname (the catalog's name-clash case, where one stays unticked), the new row inherits the old row's description, options and flags (including `(disabled)`), and the log says "Moved 1 entry ... to its new folder" for a library that did not move. The result is a valid table, only a misleading description and message.
**Fix:** Count an entry as moved only when the old path no longer exists in `scanned_paths` (the library really left that place), not when it is merely not selected.

### IN-10: Redundant `AttributeError` guard in `_drops_empty_staging`

**File:** `kicad_lib_manager/catalog/pcm_ops.py:340-345`
**Category:** necessity
**Issue:** The wrapper catches `AttributeError` for "a plan without KiCad's settings has no add-on folder". That case cannot occur here: `_third_of_plan` and `_third_of_staged` (lines 352-357) already return `None` when `setup is None`, and `_make_plan` only ever passes `None`, never an `Issue`, as `setup` (lines 266-269, 673-676, 906-908). The only remaining way to reach the `except` is a caller passing an object that is not a plan or staged download, which the typed signatures rule out. It rests on judgment (a test fake could in principle pass such an object), hence Info.
**Fix:** Remove the `try/except AttributeError`; keep the `None` handling in the two helpers.

---

_Reviewed: 2026-12-01_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
