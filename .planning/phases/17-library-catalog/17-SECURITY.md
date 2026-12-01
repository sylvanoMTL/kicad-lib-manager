---
phase: "17"
slug: "library-catalog"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
block_on: high
created: "2026-12-01"
---

# Phase 17 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

The register is the union of the `<threat_model>` blocks of plans 17-01 to 17-39 (158 rows: 154 mitigate, 4 accept; 84 high, 45 medium, 29 low). Every row was verified at ASVS level 1 (grep-level evidence of the named control and, where the register names one, the test that pins it). Evidence pointers are repo-relative `path:line` as of the audit commit; they drift as the code changes.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| remote repository -> local clone | every file and git setting of a downloaded library is untrusted | plans 17-01 |
| app -> git child process | argv and environment decide what git may run or contact | plans 17-01 |
| staging folder -> collection | only a checked download is renamed into ThirdParty/<id> | plans 17-01 |
| Qt event loop -> worker threads | a timer firing after close starts a thread the delete destroys | plans 17-02 |
| clone's own .git/config -> every later git call | a restored or edited clone config can name programs git runs | plans 17-03 |
| network git -> commit path | the commit path must never gain a route to a remote | plans 17-03 |
| user-typed address -> git argv and folder names | the address becomes a URL, an id and a folder | plans 17-04 |
| catalog.json on disk -> app | hand-editable, may come from another machine | plans 17-04 |
| clone files -> scan results and the saved scan | downloaded footprints are parsed; partial downloads must not be cached | plans 17-05 |
| app -> KiCad's kicad_common.json | per-library variables are written into KiCad's settings | plans 17-05 |
| staging clone -> app | every file of the download is untrusted input to the check | plans 17-06 |
| GitHub API answer -> app | size, branch and licence come from an untrusted JSON body | plans 17-07 |
| app -> collection folder | Add writes ThirdParty, catalog.json and .gitignore | plans 17-07 |
| tests -> the owner's real collection | corpus tests read the real Würth library only when the owner opts in | plans 17-08 |
| script -> the owner's main collection repository | destructive git operations on the checkout KiCad reads | plans 17-09 |
| snapshots and catalog.json -> pass checks | inputs decide whether the removal may run | plans 17-09 |
| remote branch -> local clone | an update brings new, untrusted content and may change shape (LFS, force-push) | plans 17-10 |
| app -> ThirdParty deletes | Remove deletes a whole folder tree | plans 17-10 |
| catalog record, clone names, API texts -> labels | names and reasons come from files and repositories the user does not control | plans 17-11 |
| GUI thread -> filesystem and network | a slow drive or network must never freeze the window | plans 17-11 |
| main window actions <-> catalog jobs | both write the collection; they must not overlap | plans 17-12 |
| app exit -> child git processes | a running ls-remote must not outlive the app | plans 17-12 |
| user -> collection writes | the preview is the only gate between a download and the collection | plans 17-13 |
| licence data -> the user's decision | the acknowledgement must reflect a real choice | plans 17-13 |
| catalog job result -> KiCad settings | a new library's variables are offered for KiCad's kicad_common.json | plans 17-14 |
| scan selection -> generated tables | the selection decides which managed entries Generate writes | plans 17-14 |
| user -> destructive delete | Remove deletes a folder tree in the collection | plans 17-15 |
| tool repository -> public GitHub | docs are published | plans 17-16, 17-26 |
| owner's machine -> GitHub | the first real downloads of third-party repositories | plans 17-17 |
| scratch setup -> real setup | the checks must not reach the main checkout or the real KiCad settings | plans 17-17 |
| app's curated list -> every user's one-click Add | curated entries are added with fewer checks by the user | plans 17-18 |
| KiCad's add-on list -> catalog | 4ms and Alternate-KiCad-Library now reach the catalog from KiCad's reviewed list instead of the app's own list | plans 17-18 |
| rehearsal copy -> main checkout | the copy must never write the checkout KiCad reads | plans 17-19 |
| app and script -> the checkout KiCad reads | the live change of the owner's working KiCad setup | plans 17-20 |
| download -> check thread -> window | counts from the check of an untrusted download reach the GUI thread | plans 17-21 |
| catalog.json -> names in the window and the log | an entry's address and id are untrusted text | plans 17-21 |
| repository.kicad.org / gitlab.com -> app | KiCad's add-on list is untrusted network data | plans 17-22 |
| cache file -> app | the kept copy beside settings.ini can be edited by anyone with access to the user's profile | plans 17-22 |
| Resources links -> git | a link from the list may become the address the catalog downloads | plans 17-22 |
| downloaded library files -> scan -> log | file names and model paths of a third-party library reach the log text | plans 17-23 |
| scan thread -> GUI thread | progress counts cross threads | plans 17-23 |
| downloaded symbol files -> name rule | an untrusted library decides, through its links, whether its names get PCM_ | plans 17-24 |
| catalog.json -> scan -> library tables | the recorded rule ends up in table nicknames | plans 17-24 |
| catalog -> KiCad's add-on manager state | the folder, settings and table rows KiCad's manager owns | plans 17-24 |
| KiCad's add-on list -> window | names, descriptions, licences and links from the network are shown and may start an Add | plans 17-25 |
| listing -> Add flow | a listing's repository becomes a download | plans 17-25 |
| owner check -> real app state and real KiCad settings | a rehearsal must not change the owner's working setup | plans 17-27 |
| command line / environment -> folders the app writes | the switch value decides where settings and backups go | plans 17-27 |
| app -> KiCad's settings folder and add-on folder | the app writes KiCad's own record and folders, which KiCad's manager reads | plans 17-28 |
| KiCad's add-on list -> the record | the package metadata written into KiCad's file comes from the list | plans 17-28 |
| tests and rehearsals -> the owner's real KiCad setup | a test or `--scratch-root` run must never reach the real add-on folder or record | plans 17-28 |
| test suite -> the app's own curated list | tests must keep proving curated-library behaviour without depending on a list that changes | plans 17-29 |
| internet -> app | the package zip comes from an address in KiCad's list, possibly through redirects to other hosts | plans 17-30 |
| zip content -> KiCad's add-on folder | names and sizes inside the zip decide what is written on disk | plans 17-30 |
| network module -> commit path | the commit path must never reach a network module | plans 17-30 |
| KiCad's add-on folder -> the main window | files KiCad's manager (or the app) placed are read and shown | plans 17-31 |
| the group -> Generate Tables | read-only libraries must never reach the table writer | plans 17-31 |
| KiCad's add-on list -> version choice | the list decides which zip address and check value are used | plans 17-32 |
| KiCad's record -> statuses | what KiCad's manager installed decides what the app may touch | plans 17-32 |
| app -> KiCad's add-on folder and record | moves, deletes and the record write in KiCad's own places | plans 17-33 |
| KiCad running -> the same files | KiCad holds its record in memory and may open files in the add-on folder | plans 17-33 |
| user -> KiCad's folders through the window | every write in KiCad's add-on folder and record starts from a button press | plans 17-34 |
| window close -> running jobs | a closed window must not leave a download or a half write | plans 17-34 |
| typed web address -> catalog | a user-typed address may name a repository KiCad's list already holds | plans 17-35 |
| KiCad's record -> buttons | the buttons offered decide what the app may change in KiCad's folders | plans 17-35 |
| user -> KiCad's folders through Update and Remove | destructive changes in KiCad's own places | plans 17-36 |
| startup -> network | the update check reads KiCad's list at every start | plans 17-36 |
| repository -> public | the documents are published with the tool repository | plans 17-37 |
| app -> the owner's real KiCad setup | the live run writes KiCad's add-on folder and its installed list | plans 17-38 |
| rehearsal -> real folders | the scratch rehearsal must not reach the real ones | plans 17-38 |
| the app -> KiCad's add-on folder | the app deletes its own staging folder inside a folder KiCad and its manager own | plans 17-39 |
| the app -> KiCad's list of installed add-ons | a record entry without folders is removed only through the existing KiCad-way Remove | plans 17-39 |
| typed text -> Destination | a typed folder decides where Generate Tables writes | plans 17-39 |

---

## Threat Register

T-17-SC (no package installed) repeats once per plan and is listed once.

| Plan | Threat ID | Category | Component | Severity | Disposition | Mitigation (evidence) | Status |
|------|-----------|----------|-----------|----------|-------------|-----------------------|--------|
| 17-01..17-39 | T-17-SC | Tampering | npm/pip/cargo installs (one row per plan, 39 plans) | high | mitigate | requirements.txt:1 holds only PySide6==6.12.0; requirements-dev.txt:1-5 only the existing pytest, pytest-qt, pytest-xdist, pytest-timeout, unchanged since the repository import; every phase-17 module imports stdlib or PySide6 only | closed |
| 17-01 | T-17-01 | Elevation of privilege | gitnet clone (hooks, templates, LFS filters, fsmonitor) | high | mitigate | kicad_lib_manager/catalog/gitnet.py:26-46 (core.hooksPath=, filter.lfs.*), :139-147 (GIT_CONFIG_GLOBAL, GIT_LFS_SKIP_SMUDGE), :339 (--template=); tests/test_catalog_tracer.py:138 test_hardened_argv_and_env (passed); tests/test_catalog_gitnet_git.py:80 test_hostile_global_hooks_do_not_run (slow, present) | closed |
| 17-01 | T-17-02 | Tampering | ops.register_add (half-made clone registered) | medium | mitigate | kicad_lib_manager/catalog/ops.py:581 (.staging/<id>.<hex>), :602 validate before :741 move, :766-768 move back on failed save; tests/test_catalog_tracer.py:88 (slow, present) | closed |
| 17-01 | T-17-03 | Denial of service | StreamedProcess cancel (git-remote-https left running) | medium | mitigate | kicad_lib_manager/procs.py:57-70 kill_tree (taskkill /T /F, killpg), :153 poll 0.2 s; tests/test_procs_stream.py:75 (passed); tests/test_catalog_tracer.py:103 (slow) | closed |
| 17-02 | T-17-04 | Denial of service | MigrationDialog timers after close (process abort) | low | mitigate | kicad_lib_manager/widgets/migration_dialog.py:1890-1891 (timers stopped in done), :1126-1127 (_reap), :378/:405 _closing guards; tests/test_migration_dialog.py:718 (passed) | closed |
| 17-03 | T-17-05 | Elevation of privilege | in-clone git calls (core.fsmonitor, sshCommand, pager, aliases in .git/config) | high | mitigate | kicad_lib_manager/catalog/gitnet.py:534-577 config_problems; kicad_lib_manager/catalog/ops.py:855-871 _clone_problem runs at :939 and :989 before every in-clone call on an installed clone; gitnet.py:32,43-44 -c overrides; ops.py:953 fetch uses the manifest URL; tests/test_gitnet.py:406 (passed) | closed |
| 17-03 | T-17-06 | Spoofing | transport and credentials (http downgrade, GCM window, prompt hang) | high | mitigate | kicad_lib_manager/catalog/gitnet.py:27-30 (helper and askPass cleared, protocol.allow=never plus https), :141-142 (GIT_TERMINAL_PROMPT=0, GCM_INTERACTIVE=Never), :200-204 userinfo refused; kicad_lib_manager/procs.py:222 stdin DEVNULL; tests/test_gitnet.py:464 (passed); tests/test_catalog_gitnet_git.py:125 (slow) | closed |
| 17-03 | T-17-07 | Tampering | discovery from a clone folder into the collection repo | high | mitigate | kicad_lib_manager/catalog/gitnet.py:219-223 .git pre-check, :148-149 GIT_DIR/GIT_WORK_TREE; tests/test_catalog_gitnet_git.py:200 (slow) | closed |
| 17-03 | T-17-08 | Elevation of privilege | network reachable from the commit path | high | mitigate | tests/test_catalog_layering.py:93 NETWORK_MODULES, :471 test_commit_path_cannot_reach_the_network (passed) | closed |
| 17-04 | T-17-09 | Tampering | manifest.load (ids, folders, URLs, sizes from an untrusted file) | high | mitigate | kicad_lib_manager/catalog/manifest.py:279-280 (1 MB cap before parse), :172-239 typed fields, :177 valid_id, :93-96 folder derived, :205 safe_var_folder, :291-297 newer format read-only; tests/test_catalog_manifest.py (passed) | closed |
| 17-04 | T-17-10 | Tampering | catalog variable names (PCM and KiCad variables) | high | mitigate | kicad_lib_manager/catalog/manifest.py:30-52 deny patterns (KICAD\d+_, .*_3RD_PARTY, system names), :99-108; tests/test_catalog_vars.py:59 (passed) | closed |
| 17-04 | T-17-11 | Spoofing | parse_github_url (other hosts, user info, ports) | medium | mitigate | kicad_lib_manager/catalog/urls.py:86-104 (https, netloc exactly github.com, so no port or userinfo, no query or fragment), :23 owner regex; gitnet.py:341 `--` before the URL; tests/test_catalog_urls.py (passed). See Observation 1 | closed |
| 17-05 | T-17-12 | Tampering | scanner and fingerprint reading ThirdParty/.staging | medium | mitigate | kicad_lib_manager/library_scanner.py:479; kicad_lib_manager/scan_cache.py:100; tests/test_scan_catalog.py:46 (passed) | closed |
| 17-05 | T-17-13 | Tampering | sync_kicad_path_vars with catalog variables | high | mitigate | kicad_lib_manager/library_scanner.py:318-337 (no write without a confirm), :341 re-read, :365 only-vars proof, :382-385 backup, :217 extras never replace own vars; kicad_lib_manager/catalog/manifest.py:139 valid_var_name filter; tests/test_catalog_path_vars.py (passed) | closed |
| 17-05 | T-17-14 | Denial of service | `${VAR}` model check over a huge clone | low | accept | see Accepted Risks Log | closed (accepted) |
| 17-06 | T-17-15 | Tampering | links and junctions in a download (escape from ThirdParty) | high | mitigate | kicad_lib_manager/catalog/validate.py:140-145 (islink/isjunction), :202-215 links not followed, :503-508 refusal; gitnet.py:340 core.symlinks=false; tests/test_catalog_validate.py:158 (passed) | closed |
| 17-06 | T-17-16 | Denial of service | Git LFS pointers or downloads | medium | mitigate | kicad_lib_manager/catalog/validate.py:160-181, :224, :234, :501-502; gitnet.py:40-42, :145; tests/test_catalog_validate.py:116, :137 (passed) | closed |
| 17-06 | T-17-17 | Denial of service | reading huge files during the check | low | mitigate | kicad_lib_manager/catalog/validate.py:176-180 (only files under 1 KB, 100-byte read), :49 64 KB licence, :55-56 64 KB for attributes and metadata, :66 SAMPLE_LIMIT 200 | closed |
| 17-07 | T-17-18 | Spoofing | repo_info redirects and body | medium | mitigate | kicad_lib_manager/catalog/githubapi.py:46-51 redirects only to https://api.github.com/, :23 256 KB cap, :81-101 typed fields; ops.py:352, :361 valid_branch; tests/test_catalog_githubapi.py (passed) | closed |
| 17-07 | T-17-19 | Denial of service | disk exhaustion by a large repository | medium | mitigate | kicad_lib_manager/catalog/ops.py:427-428 pre-check with margin, :590-599 free-space watch stops the clone; gitnet.py:339 depth 1, single branch, no tags; tests/test_catalog_ops.py:195 (passed) | closed |
| 17-07 | T-17-20 | Tampering | deletes (staging, discard) | high | mitigate | kicad_lib_manager/fsutil.py:292-325 remove_tree (link refusal, strict containment); ops.py:584, :635, :657, :1205; tests/test_fsutil.py:490, :500, :512 (passed) | closed |
| 17-07 | T-17-21 | Information disclosure | logged stderr or URLs | low | mitigate | kicad_lib_manager/catalog/gitnet.py:153-155 strip_userinfo, used at :197 and :250; urls.py:93; githubapi.py:122-130 (no token) | closed |
| 17-08 | T-17-22 | Tampering | a test reading or writing the real ThirdParty folder without the corpus marker | medium | mitigate | tests/test_corpus_audit.py:23 (_DATA includes ThirdParty) (passed) | closed |
| 17-08 | T-17-23 | Repudiation | the conversion silently losing the importer's Würth name check | low | mitigate | kicad_lib_manager/importer/verify.py:238-246; tests/test_install_verify.py:432 (passed) | closed |
| 17-09 | T-17-24 | Tampering | apply on the owner's collection | high | mitigate | scripts/catalog/wurth_to_catalog.py:819-824 dry run unless --apply, :814-818 refusals before any write, :675-682 bundle create and verify, then the tag, :662-727 fixed order that stops at the first failure, :712 post-checks, :99-135 ALLOWED_GIT; tests/test_wurth_to_catalog.py:446, :468, :576, :634 | closed |
| 17-09 | T-17-25 | Denial of service | loss of the 2.7 GB module data or of the old state | high | mitigate | scripts/catalog/wurth_to_catalog.py:695-700 module data moved (:217-229; the source is removed only after a full copy), :597-613 way back printed; tests/test_wurth_to_catalog.py:661 (slow) | closed |
| 17-09 | T-17-26 | Tampering | KiCad open during the removal (STEP files held, config rewritten on exit) | medium | mitigate | scripts/catalog/wurth_to_catalog.py:408-412 refuses while kicad_running() | closed |
| 17-10 | T-17-27 | Tampering | update time-of-check/time-of-use (remote moves between preview and apply) | high | mitigate | kicad_lib_manager/catalog/ops.py:979-1017 reset to plan.new only, with clean tree :1003-1007 and LFS :1008-1012 checked again; gitnet.py:447-456; tests/test_catalog_ops_git.py:258 (slow) | closed |
| 17-10 | T-17-28 | Tampering | a library adopting LFS or hooks later | medium | mitigate | kicad_lib_manager/catalog/ops.py:902-910 (.gitattributes read through cat-file, gitnet.py:514-520), :969, :1011; gitnet.py:40-42; tests/test_catalog_ops_git.py:185 (slow) | closed |
| 17-10 | T-17-29 | Tampering | partial Remove | medium | mitigate | kicad_lib_manager/catalog/ops.py:1171-1180 rename first, :1181-1195 entry second (moved back on failure), :1204-1214 delete last; tests/test_catalog_ops_update.py:403, :426, :440 (passed) | closed |
| 17-10 | T-17-30 | Denial of service | update check hanging the start | medium | mitigate | kicad_lib_manager/catalog/gitnet.py:49 (20 s); kicad_lib_manager/catalog/status.py:305-356 (offline after the first timeout :351/:333, cancel :329, ls-remote only) | closed |
| 17-11 | T-17-31 | Spoofing | library names with markup or mnemonics in labels | low | mitigate | kicad_lib_manager/widgets/catalog_pages.py:248-255 plain_label, :314-364 LinkLabel (the only rich label, escaped); catalog_dialog.py:3224; no button text carries a library name; tests/test_catalog_dialog.py:512, tests/test_catalog_dialog_geometry.py:341 (passed) | closed |
| 17-11 | T-17-32 | Denial of service | Git check, variable read, update check on the GUI thread | medium | mitigate | kicad_lib_manager/widgets/background.py:147-180 daemon threads; kicad_lib_manager/widgets/catalog_dialog.py:521-523 generation and cancel event, :1182-1189 _stop_background on close (:3209, :3283) and on set_root (:1972) | closed |
| 17-12 | T-17-33 | Tampering | folder switch, Rescan or Generate during a catalog job (torn scan, wrong root) | high | mitigate | kicad_lib_manager/main_window.py:1071-1077 _switch_refusal, :1397-1426 _refresh_busy_controls, :3070 set_blocked; tests/test_main_window_catalog.py:502, :514, :522, :580 (passed) | closed |
| 17-12 | T-17-34 | Denial of service | update check at exit (orphan git, QThread abort) | medium | mitigate | kicad_lib_manager/main_window.py:2976 background check, :2871-2879 _stop_catalog_check, :3424 in closeEvent; tests/test_main_window_catalog.py:678 (passed) | closed |
| 17-13 | T-17-35 | Repudiation | licence acknowledgement | medium | mitigate | kicad_lib_manager/widgets/catalog_pages.py:1039, :1092 tick created unchecked (setChecked(True) appears nowhere); catalog_dialog.py:2694; ops.py:726-733 refusal, :747-750 date stored; tests/test_catalog_dialog_add.py:422 (passed) | closed |
| 17-13 | T-17-36 | Tampering | Enter or Esc confirming a preview | medium | mitigate | kicad_lib_manager/widgets/catalog_dialog.py:2300-2306, :2325-2342; tests/test_catalog_dialog_add.py:993 (passed) | closed |
| 17-13 | T-17-37 | Denial of service | worker acting on a closed window | low | mitigate | kicad_lib_manager/widgets/catalog_dialog.py:3239-3283; tests/test_catalog_dialog_add.py:905 (passed) | closed |
| 17-14 | T-17-38 | Tampering | path variables written after an Add | high | mitigate | kicad_lib_manager/main_window.py:2423-2442 (No is the default; KiCad-open variant :2424-2425), :2519-2524 and :3048-3053 extra_vars through manifest.path_vars (manifest.py:139); tests/test_main_window_catalog_jobs.py:334 (passed) | closed |
| 17-14 | T-17-39 | Tampering | duplicate nicknames ticked for Generate | medium | mitigate | kicad_lib_manager/catalog/selection.py:26; kicad_lib_manager/main_window.py:1732 (called :1557, :1657, :3233); tests/test_catalog_selection.py:29 (passed) | closed |
| 17-15 | T-17-40 | Tampering | Remove without a deliberate confirmation | high | mitigate | kicad_lib_manager/widgets/catalog_dialog.py:2306, :2336-2337; catalog_pages.py:1651-1652, :1783-1785; tests/test_catalog_dialog_update.py:168, :772 (passed) | closed |
| 17-15 | T-17-41 | Tampering | update applied without the preview | medium | mitigate | kicad_lib_manager/widgets/catalog_dialog.py:805 and :3000-3017 (the only apply_update call); tests/test_catalog_dialog_update.py:582, :657 (passed) | closed |
| 17-16 | T-17-42 | Information disclosure | docs naming workstation paths or private repositories | medium | mitigate | scripts/prepublish_scan.py --tree clean; .githooks/pre-push; .github/workflows/ci.yml:31; tests/test_docs_split.py:132 (passed) | closed |
| 17-17 | T-17-43 | Tampering | a check writing the real KiCad settings or the main checkout | high | mitigate | owner-run: .planning/phases/17-library-catalog/17-17-SUMMARY.md:43-45 (real KiCad settings and the main checkout were not written). See Observation 4 | closed |
| 17-17 | T-17-44 | Spoofing | a credential window for a private address | medium | mitigate | kicad_lib_manager/catalog/gitnet.py:27-28, :141-142; tests/test_catalog_tracer.py:138 (passed); the optional step 4 was skipped (17-17-SUMMARY.md:12) | closed |
| 17-18 | T-17-45 | Tampering | an unverified library in the curated list | low | mitigate | kicad_lib_manager/catalog/curated.py:78-95 (Würth only); every Add runs ops.py:602 validate_staging and the licence page | closed |
| 17-18 | T-17-68 | Spoofing | a library listed both curated and in KiCad's list with different data | low | mitigate | kicad_lib_manager/catalog/status.py:159-162 (curated wins on the repository key); tests/test_catalog_status.py:381 (passed); SparkFun is no longer curated (D-44) | closed |
| 17-19 | T-17-46 | Tampering | rehearsal touching the real KiCad settings, the real app settings and backups, or the main checkout | high | mitigate | owner-run: .planning/phases/17-library-catalog/17-19-SUMMARY.md:42-44, :55, :61 | closed |
| 17-19 | T-17-72 | Tampering | the 4ms list check leaving a library or a table entry in the copy before the Würth snapshots | low | mitigate | owner-run: 17-19-SUMMARY.md:56, :78 | closed |
| 17-20 | T-17-47 | Tampering | live conversion breaking the owner's KiCad | high | mitigate | owner live run: .planning/phases/17-library-catalog/17-20-SUMMARY.md:50-60 (KiCad closed, verified bundle, dry run, post-checks, KiCad 3D check), :114 way back saved | closed |
| 17-20 | T-17-48 | Denial of service | loss of the old module data | high | mitigate | 17-20-SUMMARY.md:111 module data moved, :60 backups kept. See Observation 5 | closed |
| 17-20 | T-17-73 | Tampering | the live run silently using the rehearsal's scratch folder, so the real tables and settings are not converted | medium | mitigate | 17-20-SUMMARY.md:52 | closed |
| 17-21 | T-17-49 | Denial of service | progress from a check of 11,000 files flooding the GUI thread | low | mitigate | tests/test_catalog_dialog_add.py:366 (passed); kicad_lib_manager/widgets/catalog_dialog.py:1532-1541 | closed |
| 17-21 | T-17-50 | Tampering | a hand-edited address or id shown as markup | low | mitigate | kicad_lib_manager/catalog/urls.py:52-60, :86-104; kicad_lib_manager/widgets/catalog_pages.py:248-255 | closed |
| 17-22 | T-17-51 | Spoofing | repository.json pointing the packages file at another host | high | mitigate | kicad_lib_manager/catalog/addons.py:35, :250-261, :264-270, :315; tests/test_catalog_addons.py:316, :346 (passed) | closed |
| 17-22 | T-17-52 | Tampering | a changed packages file or cache | medium | mitigate | kicad_lib_manager/catalog/addons.py:363 (kept copy used only on a hash match), :369-370 mismatch refused before the :374 keep, :397 kept copy parsed by the same checks; tests/test_catalog_addons.py:441 (passed). See Observation 2 | closed |
| 17-22 | T-17-53 | Denial of service | huge or deeply nested JSON, thousands of packages | medium | mitigate | kicad_lib_manager/catalog/addons.py:36-43 caps, :226 and :309 RecursionError, :233 MAX_LISTINGS | closed |
| 17-22 | T-17-54 | Elevation of privilege | a Resources link that is not a GitHub repository reaching git | high | mitigate | kicad_lib_manager/catalog/addons.py:106-133 (only parse_github_url refs); tests/test_catalog_addons.py:202 (passed); since D-38 listings never reach git at all (T-17-102) | closed |
| 17-22 | T-17-55 | Tampering | a package zip downloaded or extracted | high | mitigate | kicad_lib_manager/catalog/addons.py:7; tests/test_catalog_addons.py:111 (passed). See Superseded mitigations | closed (superseded in part) |
| 17-22 | T-17-56 | Information disclosure | personal details sent with the request | low | mitigate | kicad_lib_manager/catalog/addons.py:45, :289 (generic User-Agent only), :273-275 (no cookie or credential handler) | closed |
| 17-23 | T-17-57 | Denial of service | a timer or worker outliving the window, or a progress flood | low | mitigate | kicad_lib_manager/widgets/refresh_overlay.py:53-58; tests/test_main_window_catalog_jobs.py:720, tests/test_scan_source.py:213 (passed) | closed |
| 17-23 | T-17-58 | Repudiation | a summary hiding which files have a problem | low | accept | see Accepted Risks Log | closed (accepted) |
| 17-23 | T-17-59 | Tampering | a name or path with markup in the log or the overlay | low | mitigate | kicad_lib_manager/widgets/refresh_overlay.py:86, :100 (PlainText); kicad_lib_manager/widgets/log_panel.py:39 html.escape | closed |
| 17-24 | T-17-60 | Tampering | a hand-edited name rule, name or add-on id in catalog.json | medium | mitigate | kicad_lib_manager/catalog/manifest.py:187-195, :28, :298-301 (the whole record is unreadable) | closed |
| 17-24 | T-17-61 | Tampering | the catalog changing what KiCad's add-on manager owns (CAT-10) | high | mitigate | kicad_lib_manager/catalog/manifest.py:34, :36 (KICAD<n>_3RD_PARTY refused); tests/test_scan_catalog.py:302 test_kicad_manager_row_is_kept (passed). See Superseded mitigations | closed (superseded in part) |
| 17-24 | T-17-62 | Tampering | a library choosing its prefix through crafted links | low | accept | see Accepted Risks Log | closed (accepted) |
| 17-25 | T-17-63 | Spoofing | a listing posing as a curated library | medium | mitigate | kicad_lib_manager/catalog/status.py:159-162; tests/test_catalog_status.py:381 (passed) | closed |
| 17-25 | T-17-64 | Tampering | markup or a hostile link in a listing's text | medium | mitigate | kicad_lib_manager/widgets/catalog_pages.py:248-255, :314-364 (https only, html.escape) | closed |
| 17-25 | T-17-65 | Elevation of privilege | an Add from KiCad's list skipping a check | high | mitigate | kicad_lib_manager/widgets/catalog_dialog.py:2350-2353; kicad_lib_manager/catalog/ops.py:327, :337-340; tests/test_catalog_ops.py:783 (passed). See Superseded mitigations | closed (superseded) |
| 17-25 | T-17-66 | Denial of service | the list read blocking the window | low | mitigate | kicad_lib_manager/widgets/catalog_dialog.py:1051-1065, :1134 generation guard, :1081-1111 view sequence | closed |
| 17-26 | T-17-67 | Information disclosure | a workstation path, user name or e-mail in the docs | low | mitigate | prepublish --tree clean; tests/test_docs_split.py:132, :323 (passed) | closed |
| 17-27 | T-17-69 | Tampering | a rehearsal writing the real settings, backups or KiCad settings (the 17-17 leak) | high | mitigate | kicad_lib_manager/startup.py:204-225, applied first at :242-246; kicad_lib_manager/userdirs.py:31-48, used at fsutil.py:267, library_scanner.py:76, catalog/kicad_pcm.py:486; tests/test_scratch_root.py:188 (passed); run guards tests/conftest.py:270-306 | closed |
| 17-27 | T-17-70 | Tampering | a mistyped switch silently using the real folders | medium | mitigate | kicad_lib_manager/startup.py:188-202, :219-223 (exit 2); tests/test_scratch_root.py:275 (passed) | closed |
| 17-27 | T-17-71 | Repudiation | not noticing which folders a run used | low | mitigate | kicad_lib_manager/startup.py:225; tests/test_scratch_root.py:90 (passed) | closed |
| 17-28 | T-17-74 | Tampering | an entry KiCad cannot parse hiding every later entry of installed_packages.json | high | mitigate | kicad_lib_manager/catalog/kicad_pcm.py:713-744; pcm_ops.py:210; tests/test_kicad_pcm.py:241 (passed) | closed |
| 17-28 | T-17-75 | Tampering | a write while KiCad holds its installed list in memory, undone or lost when its manager window closes | high | mitigate | kicad_lib_manager/kicad_process.py:21-46 (None when the process list cannot be read); kicad_lib_manager/catalog/pcm_ops.py:59-72, :263-265, :507-509; tests/test_pcm_ops.py:112 (passed). Partly open at audit time (code review WR-01: a failed or non-zero process listing read as "closed"); fully closed by 878b6fc (a non-zero exit, an empty listing or a message line read as unknown), tests/test_kicad_process.py test_strict_check_reads_a_failed_listing_as_unknown_never_as_closed and siblings (passed) | closed (after WR-01 fix) |
| 17-28 | T-17-76 | Tampering | a test or a rehearsal writing the real 3rdparty folder or the real record | high | mitigate | kicad_lib_manager/catalog/kicad_pcm.py:479-488, :516-528; tests/conftest.py:551 _isolated_addon_folder; tests/customfixtures.py:486 (run digest) | closed |
| 17-28 | T-17-77 | Tampering | a folder path built from an identifier of the list | medium | mitigate | kicad_lib_manager/catalog/kicad_pcm.py:313-315; pcm_ops.py:208-209, :476-480, :524-527, :766-768 | closed |
| 17-28 | T-17-78 | Denial of service | a failed or half write losing KiCad's record | medium | mitigate | kicad_lib_manager/catalog/kicad_pcm.py:774-786 backup, :789-806 atomic write and re-parse; pcm_ops.py:535-546 record written last, undone on failure | closed |
| 17-28 | T-17-79 | Tampering | an unknown file layout rewritten in a shape KiCad does not expect | medium | mitigate | kicad_lib_manager/catalog/kicad_pcm.py:698-708; pcm_ops.py:510-512, :746-748, :967-969 | closed |
| 17-29 | T-17-80 | Repudiation | a test that keeps passing only because SparkFun stays curated, hiding a broken curated-library path | low | mitigate | tests/catalogfixtures.py:52-75 (sample injected); kicad_lib_manager/catalog/curated.py:78 | closed |
| 17-30 | T-17-81 | Tampering | zip-slip ('..', absolute, drive, ':', device names, backslash tricks) | high | mitigate | kicad_lib_manager/catalog/pcm_zip.py:130-185 headers judged first (kicad_lib_manager/importer/package.py:152-173; pcm_zip.py:91-100 device names, :144 backslashes), :224-226 target inside check; tests/test_pcm_zip.py:69, :75 (passed) | closed |
| 17-30 | T-17-82 | Denial of service | zip bomb (entry count, declared size, ratio) | high | mitigate | kicad_lib_manager/catalog/pcm_zip.py:20-22, :101-105, :156 (200:1 above 1 MB, importer/package.py:20-21), :189-200 real bytes counted; tests/test_pcm_zip.py:102, :108, :118, :141, :241 (passed) | closed |
| 17-30 | T-17-83 | Elevation of privilege | a link or reparse point inside a zip | high | mitigate | kicad_lib_manager/importer/package.py:168-172; kicad_lib_manager/catalog/pcm_zip.py:238-240; tests/test_pcm_zip.py:80, :84, :231 (passed) | closed |
| 17-30 | T-17-84 | Tampering | a swapped or corrupted download | high | mitigate | kicad_lib_manager/catalog/pcm_download.py:152-174 (SHA-256 while streaming, :172 compare), :229-232 part file always deleted; tests/test_pcm_download.py (passed) | closed |
| 17-30 | T-17-85 | Spoofing | redirect or address to an unsafe place (http, IP literal, localhost, user name, port) | high | mitigate | kicad_lib_manager/catalog/pcm_download.py:58-78 safe_address, :84-93 redirect rule (at most 5), :96-98 no cookie or credential handler, :196 checked before the request | closed |
| 17-30 | T-17-86 | Elevation of privilege | plugin code installed with a library package | high | mitigate | kicad_lib_manager/catalog/pcm_zip.py:25, :164-165; tests/test_pcm_zip.py:166 (passed) | closed |
| 17-30 | T-17-87 | Elevation of privilege | the commit path reaching the new network module | medium | mitigate | tests/test_catalog_layering.py:93, :471 (passed) | closed |
| 17-30 | T-17-88 | Denial of service | a stalled or endless download | medium | mitigate | kicad_lib_manager/catalog/pcm_download.py:28 (30 s per read), :145, :163 size cap, :157 cancel per chunk, :229-232 | closed |
| 17-31 | T-17-89 | Tampering | add-on libraries leaking into the selection, the saved scan or Generate Tables, writing duplicate rows beside KiCad's | medium | mitigate | kicad_lib_manager/models.py:152 AddonScan; tests/test_main_window_addons.py:206 (passed) | closed |
| 17-31 | T-17-90 | Denial of service | the read walking a half-moved staging folder or plugin folders | low | mitigate | kicad_lib_manager/library_scanner.py:1494-1502, :1910-1912; kicad_lib_manager/main_window.py:2355-2371 | closed |
| 17-32 | T-17-91 | Tampering | the app updating a pinned package, or a package of another repository | high | mitigate | kicad_lib_manager/catalog/kicad_pcm.py:861; pcm_ops.py:686-689, :750-757; status.py:281, :291 | closed |
| 17-32 | T-17-92 | Tampering | a version with no check value, a deprecated or an incompatible version chosen | medium | mitigate | kicad_lib_manager/catalog/kicad_pcm.py:206-212, :285-310; pcm_ops.py:194-201 | closed |
| 17-32 | T-17-93 | Tampering | untrusted list fields (sizes, addresses, texts) | medium | mitigate | kicad_lib_manager/catalog/kicad_pcm.py:82-162 | closed |
| 17-32 | T-17-94 | Repudiation | an old clone and the KiCad copy shown as one library | low | mitigate | kicad_lib_manager/catalog/status.py:39, :271 | closed |
| 17-33 | T-17-95 | Tampering | half-moved folders after a failure (KiCad would adopt a folder with no record as version 0.0) | high | mitigate | kicad_lib_manager/catalog/pcm_ops.py:456-473, :538-546, :778-790, :982-994; tests/test_pcm_ops.py:347, :572, :775 (passed) | closed |
| 17-33 | T-17-96 | Tampering | Remove deleting outside the package's own folders | high | mitigate | kicad_lib_manager/catalog/pcm_ops.py:867-876, :879-886, :997 | closed |
| 17-33 | T-17-97 | Tampering | the app writing KiCad's library tables | medium | mitigate | tests/test_catalog_layering.py:82 (pcm_ops imports no table writer); tests/test_pcm_ops.py:370 (passed) | closed |
| 17-33 | T-17-98 | Tampering | KiCad started between the preview and the write, or a KiCad check that failed silently | high | mitigate | kicad_lib_manager/catalog/pcm_ops.py:507, :743, :964 (checked first in every apply), strict default at :249, :491, :656, :728, :894, :949; widgets/catalog_dialog.py:2493, :2943, :3174 | closed |
| 17-33 | T-17-99 | Denial of service | a full disk during staging and the set-aside copy | medium | mitigate | kicad_lib_manager/catalog/pcm_ops.py:152-159, :294, :710 | closed |
| 17-34 | T-17-100 | Tampering | a write without a preview, or while KiCad runs | high | mitigate | kicad_lib_manager/widgets/catalog_dialog.py:803, :2485-2495; tests/test_catalog_dialog_kicad.py:573 (passed) | closed |
| 17-34 | T-17-101 | Denial of service | a close or Cancel leaving a half download or a staging folder | medium | mitigate | kicad_lib_manager/catalog/pcm_download.py:157; widgets/catalog_dialog.py:2460, :2535, :2781, :3250-3253 | closed |
| 17-34 | T-17-102 | Tampering | a second copy made by cloning a listed library's repository | medium | mitigate | kicad_lib_manager/widgets/catalog_dialog.py:2350-2353 | closed |
| 17-35 | T-17-103 | Tampering | Add by URL creating a second copy of a listed library | medium | mitigate | kicad_lib_manager/catalog/ops.py:337-340, before repo_info at :344; tests/test_catalog_ops.py:783 (passed) | closed |
| 17-35 | T-17-104 | Tampering | buttons that change a pinned package or another repository's package | high | mitigate | kicad_lib_manager/widgets/catalog_dialog.py:1433-1440, :1897-1905; pcm_ops.py:686-689, :884-885 | closed |
| 17-35 | T-17-105 | Repudiation | an old clone silently left beside the KiCad copy | low | mitigate | kicad_lib_manager/catalog/status.py:271; widgets/catalog_dialog.py:1705 | closed |
| 17-36 | T-17-106 | Tampering | an update of a pinned or foreign package through the window | high | mitigate | kicad_lib_manager/catalog/pcm_ops.py:686-689; tests/test_catalog_dialog_kicad.py:1002 (passed) | closed |
| 17-36 | T-17-107 | Denial of service | Remove pressed by accident | medium | mitigate | kicad_lib_manager/widgets/catalog_dialog.py:3156 (same RemovePage), :2306; catalog_pages.py:1651-1652, :1783-1785 | closed |
| 17-36 | T-17-108 | Denial of service | the startup check blocking or failing loudly offline | low | mitigate | kicad_lib_manager/main_window.py:2890-2943 | closed |
| 17-36 | T-17-109 | Tampering | the startup check writing into the collection or KiCad's folders | medium | mitigate | tests/test_main_window_addons.py:359 (passed) | closed |
| 17-37 | T-17-110 | Information disclosure | a workstation path, user name or email in the docs or the UI-SPEC | medium | mitigate | tests/test_docs_split.py:132, :323; prepublish --tree clean | closed |
| 17-37 | T-17-111 | Repudiation | docs promising KiCad's manager is untouched while the app now writes its record | low | mitigate | tests/test_docs_split.py:290-308 (passed); the old sentences are absent from CLAUDE.md and README.md | closed |
| 17-38 | T-17-112 | Tampering | the rehearsal writing the real 3rdparty folder or record | high | mitigate | owner-run: .planning/phases/17-library-catalog/17-38-SUMMARY.md:50-57, :70-73. See Observation 6 | closed |
| 17-38 | T-17-113 | Tampering | the live run breaking KiCad's installed list | high | mitigate | 17-38-SUMMARY.md:40-46, :48-68, :77, :85 | closed |
| 17-38 | T-17-114 | Tampering | the live run silently using the scratch folder | medium | mitigate | 17-38-SUMMARY.md:78 | closed |
| 17-39 | T-17-115 | Tampering | pcm_ops.drop_empty_staging deleting inside KiCad's add-on folder | high | mitigate | kicad_lib_manager/catalog/pcm_ops.py:314-329; tests/test_pcm_ops.py:963 (passed) | closed |
| 17-39 | T-17-116 | Tampering | Remove of a record entry without folders while KiCad's Plugin and Content Manager is open (KiCad rewrites its record when that window closes) | medium | mitigate | kicad_lib_manager/catalog/pcm_ops.py:902-904, :964-966; tests/test_catalog_dialog_kicad.py:1322 (passed) | closed |
| 17-39 | T-17-117 | Spoofing | the Updates row and the status claiming a library is up to date when its installed version is unknown | low | mitigate | kicad_lib_manager/catalog/kicad_pcm.py:859-865; widgets/catalog_dialog.py:1906-1907 | closed |
| 17-39 | T-17-118 | Tampering | a second KiCad-way job while the main window still reads its add-on group (no hold any more) | low | mitigate | kicad_lib_manager/main_window.py:2355-2371; pcm_ops.py:507, :743, :964 | closed |
| 17-39 | T-17-119 | Tampering | a typed Destination kept through Rescan | low | accept | see Accepted Risks Log | closed (accepted) |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

### Superseded mitigations (closed, but the plan-time wording no longer matches the code)

- **T-17-61 (17-24, high):** one clause said no code reads or writes KiCad's add-on folder, `installed_packages.json` or KiCad's settings. Since D-38 to D-45 (CAT-10 reworded 2026-11-30, `17-CONTEXT.md`) the KiCad way does exactly that, on purpose. The rest of the row holds (the `KICAD<n>_3RD_PARTY` refusal, the byte-for-byte keep of KiCad's own table rows). Those writes are governed by T-17-74 to T-17-79 and T-17-95 to T-17-99, all closed.
- **T-17-55 (17-22, high):** `catalog/addons.py` still never requests a `download_url` (test passes). Since D-38 the package zip is downloaded and unpacked by `catalog/pcm_download.py` and `catalog/pcm_zip.py` under T-17-81 to T-17-88, all closed.
- **T-17-65 (17-25, high):** its two named tests (`test_add_from_kicads_list`, `test_url_of_a_not_addable_listing_is_refused`) were deleted with the D-33 clone flow (17-34, 17-35). The threat is closed by stronger controls: listing rows never clone (T-17-102); Add by URL of any listed repository is refused before any lookup (`tests/test_catalog_ops.py:783`); git only receives a `urls.parse_github_url` result (`catalog/ops.py:327`).

### Observations (non-blocking)

1. **T-17-11:** the plan says the owner and repo patterns forbid a leading dash; only the owner pattern does (`catalog/urls.py:24` allows one in the repo). The repo name only reaches git inside `https://github.com/<owner>/<repo>.git` after `--`, and the API inside a path, so option injection is still impossible.
2. **T-17-52:** when `repository.json` publishes no `sha256`, the packages file is accepted and kept without a hash check (`catalog/addons.py:369`, `:374`). The fixed-host rule still applies.
3. **Owner-run rows rest on run records, not code:** T-17-43, 44, 46, 47, 48, 72, 73, 112, 113, 114. They are one-off rehearsal or live-run procedures; the 17-17, 17-19, 17-20 and 17-38 SUMMARY files are the evidence.
4. **T-17-43:** in the 17-17 run the real KiCad settings and the main checkout stayed untouched (the row's scope); the app's own settings and backups did leak, which led to the scratch switch (T-17-69 to T-17-71, plan 17-27).
5. **T-17-48:** the plan never deleted the moved module data; the owner deleted the backups after the conversion succeeded and was pushed (17-20).
6. **T-17-112:** the real `installed_packages.json` was re-saved during the 17-38 rehearsal window with identical content; the summary attributes this to a separate real KiCad session, not the app.

### Threat Flags

All 28 SUMMARY `## Threat Flags` sections map to existing register rows (none beyond their own rows). Findings written as plain text in summaries are covered by later rows: the 17-17 settings leak (finding 8) by T-17-69 to T-17-71; the empty staging folder left in KiCad's add-on folder (17-38) by T-17-115; Remove while KiCad's manager window is open (17-38 F9) by T-17-116. No unregistered flag.

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-17-01 | T-17-14 (17-05, DoS, low) | The `${VAR}` 3D model check over a very large clone is one `os.walk` per mapped folder, the same cost as the existing Custom check, and the per-source Skip of the Loading window still applies | plan 17-05 threat model | 2026-12-01 |
| AR-17-02 | T-17-58 (17-23, Repudiation, low) | The summary log line per catalog library hides which files have a problem; it gives the count and examples, the full issue list stays in the scan result, and Rescan of one library lists its own lines | plan 17-23 threat model | 2026-12-01 |
| AR-17-03 | T-17-62 (17-24, Tampering, low) | A library can choose its own name prefix through crafted links; the only effect is `''` or `PCM_` in front of its own names, shown in the Add preview before Add Library, and it never changes a path or another library | plan 17-24 threat model | 2026-12-01 |
| AR-17-04 | T-17-119 (17-39, Tampering, low) | A typed Destination is kept through Rescan; display only. Generate Tables still checks the folder exists, warns on a wrong checkout and writes its backups first; the history changes only through Generate Tables, Browse... and the switch rule | plan 17-39 threat model | 2026-12-01 |

*Accepted risks do not resurface in future audit runs.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-01 | 158 | 158 | 0 | gsd-security-auditor (secure-phase, ASVS 1, block on high); non-slow security modules 1132 passed with `-n 0` |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-01
