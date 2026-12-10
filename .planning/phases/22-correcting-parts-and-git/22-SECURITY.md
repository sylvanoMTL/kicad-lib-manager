---
phase: "22"
slug: "correcting-parts-and-git"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-12-10"
---

# Phase 22 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| App and the user's remote | Check Remote, Check Address, Push and Pull talk to the user's own https host with Git's own sign-in (gitsync.py) | commits of Custom; the address, never a password or token |
| App and Custom | every write to the user's own Git repository (commit, Pull, undo, delete, replace) | KiCad library files, 3D models, Git's list of files and its branch |
| Downloaded or vendor content | package files, library files and the remote's commits read by the app | names, paths and field values that are shown, written into paths or committed |
| App and Git's settings | the name and email, the remote of Custom, the account-wide settings only on the user's explicit choice | identity and address |

---

## Threat Register

The full register is the union of the `<threat_model>` tables of plans 22-01 to 22-32: 81 threats (T-22-01 to T-22-80 and the supply-chain placeholder T-22-SC; 36 high, 37 medium, 8 low; 80 mitigate, 1 accept). The auditor's evidence for each one, file and line as of 8d00682, is in its verdict recorded in the audit below; the summary per group:

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-22-SC | Tampering | dependencies | high | mitigate | no dependency changed in the phase; hash-pinned build-env and the checked Dependency Walker zip | closed |
| T-22-01 to T-22-12 | Spoofing, Tampering, DoS, EoP | Commit Changes, pending.py, commit gate | low to high | mitigate | plain-text widgets, exact paths, `_precheck` at the press, caps on every parse, the layering test | closed |
| T-22-13 to T-22-15, T-22-44 to T-22-47, T-22-55, T-22-58, T-22-65, T-22-67, T-22-68 | Tampering, DoS, Repudiation | Delete Part | medium to high | mitigate | exact listings, users_after with doubt keeping the file, backups and undo, Keep Part default, the backup folder in the window and the log | closed |
| T-22-16 | Repudiation | Delete Part | low | accept | see Accepted Risks Log | closed |
| T-22-17 to T-22-19, T-22-71, T-22-72 | DoS, Tampering, Information disclosure | Git state and the busy rules | medium | mitigate | off-thread reads with time limits, one busy rule list, no network import | closed |
| T-22-20 to T-22-23, T-22-48 to T-22-50, T-22-59 to T-22-61 | Tampering, Spoofing, DoS, Repudiation | Replace a part | low to high | mitigate | MPN check, sole-use check before the first write, one transaction, the tick set only by the user, every differing field a row | closed |
| T-22-24 to T-22-26 | Tampering, Information disclosure | Git Name and Email | medium to high | mitigate | never pre-ticked, refused in a rehearsal, checked values, the privacy line | closed |
| T-22-27, T-22-28 | DoS, Spoofing | History | low | mitigate | 500 commits, 200 files, plain text | closed |
| T-22-29 to T-22-38, T-22-56, T-22-62 | EoP, Information disclosure, Tampering, Spoofing, DoS | Remote, Check Remote, Push | low to high | mitigate | https only, address checks, credentials never stored or shown, no force, one branch, trace variables dropped, time limits | closed |
| T-22-39 to T-22-43, T-22-57, T-22-69, T-22-70, T-22-73, T-22-74, T-22-79 | Tampering, EoP, DoS | Pull | medium to high | mitigate | overlap refused before any write, files told by content, put-back only of what the app wrote, the job object, left-over lock rules, Git's own hash for unchanged files | closed |
| T-22-51 to T-22-54, T-22-63, T-22-64, T-22-66 | Information disclosure, Tampering, Spoofing | docs, gate, guide pictures | low to high | mitigate | pre-publish scan of tree and history, made-up picture data, a test collection only | closed |
| T-22-75 to T-22-78, T-22-80 | Tampering, Repudiation | Undo This Commit | medium to high | mitigate | Pull's checks and its one write, whole files only, users_after, one new commit on top, shared parts named | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-22-01 | T-22-16 | A deletion is traced without a log of its own: the backup folder holds the files, the proposed `Remove {part} from {library}` commit records it, and Commit Changes (n) reminds the user while it is not committed; since T-22-58's fix the log also names the backup folder | plan 22-07 (accept disposition) | 2026-12-10 |

---

## Security Audit

| Field | Value |
|-------|-------|
| Threats found | 81 |
| Closed | 81 |
| Open | 0 |

Audit of 2026-12-10 by gsd-security-auditor (ASVS 1, block on high) on 8d00682: 80 of 81 closed, threats_open 0. One non-blocking gap, T-22-58 (medium): after a successful delete the log did not name the backup folder. Closed the same day: the main window logs `{n} files deleted, {k} kept for other parts. Backup: {folder}` after a delete (`MainWindow._on_delete_done`, `delete_part.deleted_summary`), pinned in `tests/test_main_window_delete.py`. The pre-publish scan of tree and history was clean (877 commits) and `tests/test_catalog_layering.py` green. Note on T-22-43: the app's close waits at most 20 s for the update stage; a longer one that is cut off is put right by the next step (T-22-73).

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
