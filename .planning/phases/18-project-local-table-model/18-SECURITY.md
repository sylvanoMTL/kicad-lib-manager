---
phase: "18"
slug: "project-local-table-model"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-12-04"
---

# Phase 18 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| App → KiCad's global settings folder | Generate Tables and Install Part must never write KiCad's global library lists; only Restore Backup may (D-02) | sym-lib-table / fp-lib-table rows (user configuration) |
| App → picked KiCad project | the only folder Generate Tables and Install Part write, after the shared `check_write` | project library lists, numbered backups |
| User text → path | typed or pasted folder / `.kicad_pro` path in the KiCad project box | file system paths (untrusted text) |
| KiCad lock file and process list → app | `~<name>.kicad_pro.lck` content and the process names decide "project open in KiCad" | lock JSON, process image names |
| Collection / catalog / network text → dialogs and labels | names and messages shown in boxes and labels | plain text (markup must not render) |
| Tests and owner checks → real app and KiCad state | scratch roots, fake process lists, recorded dialogs | the owner's real KiCad config, settings and lists |
| Planning records → public repository | SUMMARY files and pictures of owner checks | workstation paths, user name |

---

## Threat Register

Evidence is file:line at HEAD 8d97e14 (repo-relative). Where a threat ID repeats across plans, the latest plan's wording is used.

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-18-SC | Tampering | package installs (shared) | high | mitigate | requirements*.txt unchanged; new imports are stdlib (ctypes, getpass, socket, stat) and shiboken6 (part of PySide6) | closed |
| T-18-01 | Tampering | Generate → KiCad global lists | high | mitigate | kicad_project.py:125-143, 330-342; library_scanner.py:99-115; main_window.py:3413-3418, 3496-3498; table_generator.py:366-374, 431-435; tests/test_main_window_project.py:168 | closed |
| T-18-02 | Tampering | link / short-name / case variant of the global folder | high | mitigate | kicad_project.py:137-142 (samefile); tests/test_kicad_project.py:480 | closed |
| T-18-03 | Tampering / DoS | lock-file content | medium | mitigate | kicad_project.py:243-262, 310-311; tests/test_kicad_project.py:339-477, 490 | closed |
| T-18-04 | DoS | process list hangs | low | mitigate | kicad_process.py:98, 102 (timeout 5 s), 129-132; kicad_project.py:268-269, 300-301, 313-314 | closed |
| T-18-05 | Tampering | typed-text look-alikes | medium | mitigate | kicad_project.py:104-122, 157-158; tests/test_kicad_project.py:45, 76, 116, 145 | closed |
| T-18-06 | Tampering | KiCad opens between check and write | low | accept | backup first, atomic write (table_generator.py:476-485); see Accepted Risks | closed |
| T-18-07 | Elevation | tests reaching the real process list or config | medium | mitigate | tests/conftest.py:545-546, 599-608; CHECKOUT_CONFIG_BASE patched in the window test modules | closed |
| T-18-08 | Tampering | removal of unmanaged rows | high | mitigate | table_generator.py:156-157, 230-237, 297-311; tests/test_main_window_project.py:358-391 | closed |
| T-18-09 | Repudiation | silent row removal | medium | mitigate | table_generator.py:397-417, 476-483, 514; tests/test_main_window_project.py:391-404; tests/test_write_tables.py:255 | closed |
| T-18-10 | DoS | unreadable global list | low | mitigate | kicad_project.py:358-372; tests/test_main_window_project.py:506 | closed |
| T-18-11 | Spoofing | case-only nickname clash | low | mitigate | kicad_project.py:385-386; tests/test_kicad_project.py:531 | closed |
| T-18-12 | Tampering | remembered global folder | high | mitigate | kicad_project.py:490-511; main_window.py:1413, 1473; tests/test_main_window_project.py:828 | closed |
| T-18-13 | Spoofing | display text read as a path | medium | mitigate | main_window.py:1712-1725; tests/test_main_window_project.py:862 | closed |
| T-18-14 | DoS | dead drive in the recent list at start | low | accept | max 10 entries (kicad_project.py:442, 509); see Accepted Risks | closed |
| T-18-15 | Info disclosure | non-project entries logged | low | mitigate | kicad_project.py:490-511 (silent drop); main_window.py:1402-1415 | closed |
| T-18-16 | DoS | dead network folder typed | medium | mitigate | main_window.py:1555-1586 (off the GUI thread); tests/test_main_window_project.py:1298 | closed |
| T-18-17 | Spoofing | markup in a project name | low | mitigate | plain-text labels (main_window.py:1078-1081; widgets/log_panel.py:39); tests/test_main_window_project.py:1376 | closed |
| T-18-18 | Tampering | picking a project writes lists | medium | mitigate | main_window.py:2221-2281 (read only); tests/test_main_window_project.py:1570 | closed |
| T-18-19 | Tampering | stale resolve answer | low | mitigate | main_window.py:1562-1566, 1590, 1604 | closed |
| T-18-20 | Tampering | Install → global or non-project folder | high | mitigate | main_window.py:2405-2413, 2453-2461; table_generator.py:688-690; tests/test_main_window_project.py:1848 | closed |
| T-18-21 | Tampering | Install while the project is open | medium | mitigate | kicad_project.py:352; tests/test_main_window_import.py:756, 876 | closed |
| T-18-22 | Tampering | Restore Backup in the global folder | medium | accept | table_generator.py:775-782; widgets/backup_dialog.py:14, 42-47, 89; see Accepted Risks | closed |
| T-18-23 | Spoofing | migration view shows another project | medium | mitigate | main_window.py:2749-2768, 3413 | closed |
| T-18-24 | DoS | folder check in the dialog on the GUI thread | low | mitigate | widgets/migration_dialog.py:1820-1839 | closed |
| T-18-25 | Tampering | real global lists written during the owner check | high | mitigate | startup.py:55-64, 205-226 (--scratch-root); 18-08-SUMMARY (hashes and bytes equal) | closed |
| T-18-26 | Info disclosure | workstation paths in a SUMMARY | medium | mitigate | pre-publish scan clean; .githooks/pre-push; .github/workflows/ci.yml | closed |
| T-18-27 | Tampering | Install on its own checks (interim) | medium | accept | superseded by check_write in Install (main_window.py:2407); see Accepted Risks | closed |
| T-18-28 | Tampering | Install → global or non-project folder | high | mitigate | main_window.py:2405-2413; tests/test_main_window_import.py:755-790 | closed |
| T-18-29 | Tampering | Install while the project is open | medium | mitigate | tests/test_main_window_import.py:743-752, 776-790 | closed |
| T-18-30 | Tampering | a future caller bypasses the check | high | mitigate | table_generator.py:366-374, 431-435, 688-690 (writers refuse a global folder themselves); tests/test_write_tables.py:355-375 | closed |
| T-18-31 | Tampering | Restore blocked in the global folder | medium | mitigate | table_generator.py:759-790; tests/test_write_tables.py:377-382 | closed |
| T-18-32 | Tampering | CR-01: project B written with A's ticks | high | mitigate | main_window.py:3421-3429, 3471-3474; tests/test_main_window_project.py:2118-2156 | closed |
| T-18-33 | Spoofing | typed missing .kicad_pro | medium | mitigate | kicad_project.py:160-162, 333-336; tests/test_main_window_project.py:2206 | closed |
| T-18-34 | Tampering | stale pending tick read | low | mitigate | main_window.py:1569, 1611, 2009-2016 | closed |
| T-18-35 | DoS | GUI-thread disk access in box handlers | medium | mitigate | main_window.py:1437-1481, 3558-3571; kicad_project.py:445-451; tests/test_main_window_project.py:1149 | closed |
| T-18-36 | Info disclosure | "Existing ... table found" lines | low | mitigate | no such line in kicad_lib_manager; tests/test_main_window_project.py:779 | closed |
| T-18-37 | Tampering | Generate on an unusable folder | low | mitigate | main_window.py:1790-1829; check_write at every caller | closed |
| T-18-38 | Tampering | non-projects fill recent slots | low | mitigate | main_window.py:1610-1614; tests/test_main_window_project.py:744 | closed |
| T-18-39 | Spoofing | projects with the same stem | low | mitigate | kicad_project.py:454-487; main_window.py:1427-1430; tests/test_kicad_project.py:772, 796 | closed |
| T-18-40 | Repudiation | wrong-checkout warning hidden | low | mitigate | main_window.py:1000-1027; tests/test_main_window_root.py:1040; tests/test_checkout_warning.py:192-249 | closed |
| T-18-41 | DoS | a real modal box in a test | medium | mitigate | tests/conftest.py:621-664 (dialogs recorder and guard); tests/test_notify.py:118 | closed |
| T-18-42 | Repudiation | dialog replaces the log line | low | mitigate | widgets/notify.py:38-67 (no logging); main_window.py:3466, 3500-3504 | closed |
| T-18-43 | DoS | dialogs for background messages | low | mitigate | main_window.py:3372-3378; tests/test_main_window_catalog.py:485 | closed |
| T-18-44 | Spoofing | markup in a box | low | mitigate | widgets/notify.py:59 (plain text); tests/test_notify.py:25 | closed |
| T-18-45 | Tampering | Pin from a non-project folder | medium | mitigate | main_window.py:3222-3229; tests/test_main_window_chooser.py:397 | closed |
| T-18-46 | DoS | dialogs from automatic scans | low | mitigate | main_window.py:1950, 2003, 2306-2307, 3512, 3548; tests/test_main_window.py:883 | closed |
| T-18-47 | DoS | several dialogs for one job | low | mitigate | widgets/catalog_dialog.py:2854-2862; tests/test_catalog_dialog_update.py:918 | closed |
| T-18-48 | Spoofing | network markup in a box | low | mitigate | catalog_dialog.py:2862 → notify.py:59 | closed |
| T-18-49 | Tampering | dry run writes, or a repoint skips the check | medium | mitigate | table_generator.py:562-566, 584-588, 641-642; main_window.py:2450-2461; tests/test_table_add_entries.py:515; tests/test_main_window_import.py:876 | closed |
| T-18-50 | Tampering | a caller left on a removed wrapper | low | mitigate | no write_tables / add_library_entries left in kicad_lib_manager or scripts | closed |
| T-18-51 | Tampering | real lists written during the owner look | high | mitigate | startup.py:205-226; 18-19-SUMMARY (hashes equal) | closed |
| T-18-52 | Info disclosure | paths in a SUMMARY | medium | mitigate | pre-publish scan clean | closed |
| T-18-53 | Tampering | Import button enabled while busy | medium | mitigate | main_window.py:1099-1107, 1388-1393, 1757-1767, 2619-2631; tests/test_main_window_import.py:1213; tests/test_main_window_catalog.py:617 | closed |
| T-18-54 | Repudiation | D-26 warning lost | low | mitigate | main_window.py:1000-1027; tests/test_main_window_import.py:1226-1283 | closed |
| T-18-55 | Tampering | ticks changed with no project | medium | mitigate | main_window.py:1831-1849, 3423; widgets/library_table.py:181-235; tests/test_main_window_project.py:2604 | closed |
| T-18-56 | Tampering | the lock runs item-changed handlers | medium | mitigate | library_table.py:205-222; tests/test_library_table_widget.py:1073 | closed |
| T-18-57 | DoS | modal box inside dropEvent | medium | mitigate | main_window.py:2605, 2610-2617 (deferred); tests/test_main_window_import.py:1129 | closed |
| T-18-58 | Tampering | question hidden behind the catalog window | low | mitigate | main_window.py:2969-2973, 2989-2997, 3016 (No is the default); tests/test_main_window_catalog_jobs.py:522 | closed |
| T-18-59 | DoS | boxes kept as hidden children | low | mitigate | notify.py:64-67 (deleteLater); tests/test_notify.py:132 | closed |
| T-18-60 | Repudiation | failed discard only in the log | low | mitigate | catalog_dialog.py:2793-2796, 3029-3031; tests/test_catalog_dialog_add.py:1324; tests/test_catalog_dialog_kicad.py:1534 | closed |
| T-18-61 | Spoofing | markup in a refusal box | low | mitigate | notify.py:59 | closed |
| T-18-62 | Tampering | retry reads "unreadable" as closed | high | mitigate | kicad_process.py:89-113, 126-132; kicad_project.py:268-269, 313-314; tests/test_kicad_process.py:88-110, 178, 202 | closed |
| T-18-63 | DoS | the GUI waits up to 2 x 5 s | low | accept | busy cursor restored in finally (main_window.py:698-704); see Accepted Risks | closed |
| T-18-64 | Spoofing | two projects look the same | low | mitigate | kicad_project.py:454-487; tests/test_kicad_project.py:772, 796 | closed |
| T-18-65 | Tampering | real lists written during the owner look | high | mitigate | startup.py:205-226; 18-25-SUMMARY (hashes equal) | closed |
| T-18-66 | Info disclosure | paths in a SUMMARY | medium | mitigate | pre-publish scan clean | closed |
| T-18-67 | Tampering | a failed snapshot read as closed | high | mitigate | kicad_process.py:68-69, 74-75, 81-85, 126-132; tests/test_kicad_process.py:257, 268 | closed |
| T-18-68 | DoS | wrong ctypes prototypes or structure | medium | mitigate | kicad_process.py:31-45, 58-66, 73, 79-80; tests/test_kicad_process.py:296 (real snapshot) | closed |
| T-18-69 | Info disclosure | the snapshot lists every process | low | accept | only KiCad names are returned (kicad_process.py:133-137); see Accepted Risks | closed |
| T-18-70 | Tampering | the bar button as a second source of truth | medium | mitigate | main_window.py:1105-1107, 1388-1393; tests/test_main_window_import.py:1363; tests/test_main_window_catalog.py:572, 588 | closed |
| T-18-71 | Tampering | Rescan while the catalog finishes | medium | mitigate | main_window.py:1757-1767, 3838-3841; tests/test_main_window_catalog_jobs.py:703 | closed |
| T-18-72 | Repudiation | D-26 warning lost | low | mitigate | main_window.py:986-1028; tests/test_main_window_import.py:1226 | closed |
| T-18-73 | Spoofing | a locked tick drawn as editable | low | mitigate | library_table.py:43-88, 220; tests/test_library_table_widget.py:1170, 1209 | closed |
| T-18-74 | Tampering | drawing changes a tick | medium | mitigate | library_table.py:71-88 (paint only); tests/test_library_table_widget.py:1209, 1073 | closed |
| T-18-75 | Tampering | real lists written during the owner look | high | mitigate | startup.py:205-226; 18-29-SUMMARY (hashes equal) | closed |
| T-18-76 | Info disclosure | paths in a SUMMARY | medium | mitigate | pre-publish scan clean | closed |
| T-18-77 | DoS | a deleted origin leaves the step busy | medium | mitigate | main_window.py:3081-3090, 3156-3164, 3364; tests/test_main_window.py:2552, 2583, 2608 | closed |
| T-18-78 | Tampering | busy rules lost when Rescan moved | medium | mitigate | main_window.py:1749-1788; tests/test_main_window_import.py:1213, 1286 | closed |
| T-18-79 | Tampering | the two Import actions out of step | medium | mitigate | main_window.py:1759, 1763-1764; tests/test_main_window_catalog.py:617 | closed |
| T-18-80 | Tampering | a future writer uses the non-strict reader | low | mitigate | kicad_process.py:1-8 (docstring); tests/test_kicad_process.py:202 | closed |
| T-18-81 | Repudiation | a renamed refusals field | low | mitigate | catalog_dialog.py:2403 (reads plan.refusals directly) | closed |
| T-18-82 | Info disclosure | the check picture or its script pushed | medium | mitigate | no PNG or script tracked; both only in `<temp>/kicad-libmgr-18-31/` | closed |
| T-18-83 | Tampering | the picture run touches real settings | medium | mitigate | --scratch-root, empty environment, dialog replaced, WA_DontShowOnScreen (startup.py:229-247) | closed |
| T-18-84 | Info disclosure | paths in a SUMMARY | medium | mitigate | pre-publish scan clean | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-18-01 | T-18-06 | KiCad could open the project in the milliseconds between the check and the write; the write is atomic and a numbered backup is made first | plan 18-01 register | 2026-12-01 |
| AR-18-02 | T-18-14 | at start up to 10 recent entries are checked on the GUI thread; later checks run in the background | plan 18-04 register | 2026-12-01 |
| AR-18-03 | T-18-22 | Restore Backup may write KiCad's global lists (D-02): only the user starts it, a safety copy is made first and the dialog names the folder | plan 18-06 register | 2026-12-01 |
| AR-18-04 | T-18-27 | between waves 1 and 2 Install Part used its own checks; 18-02 ended this (Install runs check_write) | plan 18-01 register | 2026-12-01 |
| AR-18-05 | T-18-63 | a Generate or Install press can wait for up to two 5 s process reads, only when a lock of this user and host exists; a busy cursor shows meanwhile | plan 18-24 register | 2026-12-02 |
| AR-18-06 | T-18-69 | the Toolhelp snapshot reads every process image name in memory; only KiCad names are returned, nothing is logged, no per-process handle is opened | plan 18-26 register | 2026-12-02 |

*Accepted risks do not resurface in future audit runs.*

---

## Advisories (non-blocking)

1. `tests/test_notify.py:118` builds a `QMessageBox` without the `qtbot` / `qapp` fixture, so it depends on test order (run alone it aborts the process). Fix: give the test the `qtbot` fixture.
2. Two tests cited by the 18-20/18-21 plans (`test_every_import_part_button_follows_the_busy_rules`, `test_import_part_on_the_custom_row`) were removed with the 18-20 buttons by 18-27; T-18-53/54 are covered by the T-18-70/72/79 tests above.
3. The failure branches of `_snapshot_process_names` are tested through a stub returning None, not through a fake kernel32 (level 1 is met).
4. The owner-check threats (T-18-25/51/65/75) rest on the recorded hash comparisons in the summaries and on the `--scratch-root` code.
5. The `kicad_process.py` docstring names the path-variable step and the import hint as the warn-only users of `kicad_running`; the Pin step also uses it.

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-04 | 85 | 85 | 0 | gsd-security-auditor (ASVS 1, block_on high) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-04

## Security Audit 2026-12-04

| Metric | Count |
|---|---|
| Threats found | 85 |
| Closed | 85 |
| Open | 0 |
