---
phase: "19"
slug: "menu-regroup"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-12-04"
---

# Phase 19 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| App -> KiCad's settings (`kicad_common.json`, `eeschema.json`) | The path-variable step and the Pin / Unpin step write KiCad's global settings | Path variables, pinned library names, chooser columns (user config, not secret) |
| Hand-editable files -> UI | `kicad_common.json` values and `catalog.json` entries reach the Now / After dialog and the tick read | Folder paths and variable names (untrusted text) |
| User click -> write | Only an explicit Change Variables / Yes may write; Enter, Esc, Ctrl+Return and the close box never do | The write decision |
| Test suite -> real machine | Tests must never open a real modal box, read the real KiCad config or spawn the real tasklist | Real user state |
| Repository -> public | Docs, SUMMARYs and pictures must hold no workstation path or personal detail | Workstation paths, names |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-19-SC | Tampering | dependency installs | high | mitigate | No dependency, lock or requirements file changed; new imports are stdlib, PySide6 or in-package | closed |
| T-19-01 | Tampering | `path_var_rows` writing while it only reads | medium | mitigate | `library_scanner.py` reads only; `test_path_var_rows_writes_nothing` | closed |
| T-19-02 | Repudiation | Pin refusal naming path variables | low | mitigate | `PIN_CONSEQUENCE` passed to `_read_config`; `test_bad_json_and_bad_shape_write_nothing` | closed |
| T-19-03 | Elevation of privilege | hand-edited `catalog.json` variable reaching rows or KiCad | medium | mitigate | `names.path_var_owners` goes through `manifest.path_vars` (`valid_var_name`, `safe_var_folder`); `tests/test_catalog_names.py` | closed |
| T-19-04 | Information disclosure | refusal sentences naming the settings file's path | low | accept | See Accepted Risks Log AR-19-01 | closed |
| T-19-05 | Tampering | accidental yes by Enter, Space, Ctrl+Return, Esc, close box | high | mitigate | `path_vars_dialog.py`: Keep is default and focus, Change has no default / auto-default / mnemonic, `changed()` true only on an accepted Question; `tests/test_path_vars_dialog.py` | closed |
| T-19-06 | Spoofing | catalog name shown as rich text | medium | mitigate | Labels set to `PlainText`, cells are plain items; `test_names_are_shown_as_typed` | closed |
| T-19-07 | Denial of service | real `PathVarsDialog.exec()` blocking a test | medium | mitigate | autouse guard `_no_real_path_vars_dialog` in `tests/conftest.py` and its meta-test | closed |
| T-19-08 | Spoofing | elided path hiding the target folder | low | mitigate | Middle elision with the full path as tooltip on every label and cell | closed |
| T-19-09 | Tampering | moved action duplicated | medium | mitigate | Each action built once, one menu; `test_moved_actions_are_the_same_objects`, `test_shortcuts_are_unchanged_and_unique` | closed |
| T-19-10 | Tampering | busy gate lost in the move | high | mitigate | Busy list unchanged and keyed on the same objects; `test_scan_running_disables_exactly_the_ui_spec_set` | closed |
| T-19-11 | Tampering | Select All enabled while ticks are locked | medium | mitigate | `_refresh_tick_lock` sets buttons and actions from one value; `test_select_actions_follow_the_buttons_in_every_state` | closed |
| T-19-12 | Tampering | KiCad Path Variables... while busy | medium | mitigate | Enabled from `_library_actions_busy`, slot refuses on a scan, second start ignored; `test_path_variables_item_follows_the_library_folder_items` | closed |
| T-19-13 | Tampering | wrong answer mapping in the seam writes KiCad's settings | high | mitigate | `_exec_path_var_dialog` returns `changed()`; KiCad-open box defaults to decline; `test_generate_declined_leaves_kicad_config_untouched` | closed |
| T-19-14 | Repudiation | outcome log lines lost | low | mitigate | Lines kept and asserted in the main-window tests | closed |
| T-19-15 | Denial of service | deleted origin leaves the step busy | medium | mitigate | `_live_origin()` (`shiboken6.isValid`) and `except BaseException` end-and-reraise | closed |
| T-19-16 | Tampering | fixture silently answering yes | low | mitigate | Fixtures answer explicitly; the only Yes replaces an old Yes | closed |
| T-19-17 | Tampering | Already-right path writing or backing up | high | mitigate | Reads `path_var_rows` only; test checks bytes, no backup, no process check | closed |
| T-19-18 | Repudiation | refusal dialog differs from the log line | low | mitigate | Same `issue.text` logged and shown; 7 codes x 2 origins compared | closed |
| T-19-19 | Denial of service | Already-right dialog raising leaves busy | medium | mitigate | `finally` ends the step | closed |
| T-19-20 | Denial of service | renamed heading loses the saved guide section | low | mitigate | Sections and keys pinned against `help_outline()` | closed |
| T-19-21 | Information disclosure | workstation detail in the guide | medium | mitigate | Pre-publish scan clean; `tests/test_docs_split.py` | closed |
| T-19-22 | Repudiation | guide naming old File-menu places | low | mitigate | `test_guide_names_no_old_file_menu_path` | closed |
| T-19-23 | Information disclosure | workstation detail in CLAUDE.md, README, templates | medium | mitigate | Scan clean; `test_docs_hold_no_workstation_path` | closed |
| T-19-24 | Repudiation | docs naming a gone menu path | low | mitigate | CLAUDE.md menu bar and shortcuts checked against the real menu bar | closed |
| T-19-25 | Information disclosure | picture or script committed | medium | mitigate | Pictures and scripts only in `<temp>/kicad-libmgr-19-08/`; none added to the repo | closed |
| T-19-26 | Tampering | picture run touching real settings or the desktop | medium | mitigate | Scratch root, empty environment, `WA_DontShowOnScreen`, quit timer, no `exec` | closed |
| T-19-27 | Information disclosure | workstation detail in the SUMMARY or pictures | medium | mitigate | `<temp>` placeholders, made-up dialog rows, scan clean | closed |
| T-19-28 | Tampering | Unpin removing a hand pin or touching `eeschema.json` / columns | high | mitigate | `plan_unpins` drops only `Atomic_` names in order; unpin never reads or writes eeschema; `test_unpin_writes_only_the_atomic_removals` | closed |
| T-19-29 | Tampering | write without Yes (auto-toggle, stale read) | high | mitigate | `_on_pin_item` re-reads fresh and undoes Qt's toggle; question defaults to No; writes only on WRITE | closed |
| T-19-30 | Tampering | Unpin from a worktree or another checkout | medium | mitigate | `_chooser_refusal` before the question and after the re-read; unpin refusal tests | closed |
| T-19-31 | Information disclosure | tick read writing, logging or reading the real config | medium | mitigate | `atomic_libraries_pinned` only reads; test isolation of the config; `test_tick_read_writes_nothing` | closed |
| T-19-32 | Denial of service | tick read hanging or raising when the menu opens | low | mitigate | False on any OSError / Issue; no project probe on menu open (WR-03 fix); no read while busy | closed |
| T-19-33 | Repudiation | Unpin write without backup or log line | low | mitigate | Backup of `kicad_common.json` first, then `chooser.written` | closed |
| T-19-34 | Information disclosure | workstation detail in CLAUDE.md or the guide | low | mitigate | Scan clean | closed |
| T-19-35 | Information disclosure | 19-10 picture or script committed | medium | mitigate | Only in `<temp>/kicad-libmgr-19-10/` | closed |
| T-19-36 | Tampering | 19-10 picture run writing KiCad settings or reading the process list | medium | mitigate | `kicad_running`, dialogs and boxes replaced; scratch files compared byte for byte afterwards | closed |
| T-19-37 | Information disclosure | workstation detail in the 19-10 SUMMARY | low | mitigate | Placeholders only; scan clean | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

### Unregistered flags (informational, non-blocking)

- **UF-1 (low, display only):** tooltips of the Now / After dialog take text from the hand-editable `kicad_common.json`, and Qt tooltips detect rich text, so a damaged value such as `<b>x</b>` would show formatted in the tooltip only. No write and no data exposure follow. Candidate for a later small fix (escape tooltip text).
- **UF-2 (low, residual of T-19-32):** opening the Settings menu still reads `kicad_common.json` and the picked project's two library tables on the GUI thread; only the project-folder probe was removed by the WR-03 fix. A project on a dead drive could still stall that read. The declared mitigation (OSError gives no tick, no read while busy) is present.

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-19-01 | T-19-04 | Refusal sentences of the path-variable step name no settings file and only the user's own library folder (verified in code: `fs.read_failed` / `fs.bad_encoding` are rewritten without a file name; the worktree sentence names only the library folder). Low severity, local desktop app. | Plan 19-01 (accept disposition), confirmed by the security audit | 2026-12-04 |

*Accepted risks do not resurface in future audit runs.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-04 | 38 | 38 | 0 | gsd-security-auditor (ASVS L1, block_on high), after the review fixes e9cd130..174d9d3 |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-04
