---
phase: "20"
slug: "python-3-14-minimum"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
created: "2026-12-05"
---

# Phase 20 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Interpreter -> entry file | An older Python starts `kicad_lib_manager.py`; nothing of the app may run before the version check | The running interpreter's version |
| App -> Windows API | The guard calls `MessageBoxW` through ctypes | Constant title and flags, a sentence built from constants and the version |
| Test suite -> real machine | Tests must never show a real Windows box, read the real KiCad config or touch real settings | Real user state |
| Manifests -> installs | `pyproject.toml` and the requirements files decide what pip installs | Package names and pins |
| Repository -> public | Docs, SUMMARYs and pyproject must hold no workstation path or personal detail | Workstation paths, names |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-20-SC | Tampering | dependency installs | high | mitigate | No package installed; requirements files and CI unchanged; pyproject repeats the existing exact pins and has no `[build-system]`; new imports are stdlib, in-package or the pinned pytest | closed |
| T-20-01 | Tampering | package code running before the version check | low | mitigate | Entry imports only `sys` and `_pyversion` at module level, `require()` before `startup`; package `__init__` empty; `tests/test_python_minimum.py` (import order, subprocess import loads no PySide6, 3.7-grammar check of the guard files) | closed |
| T-20-02 | Denial of service | a real MessageBoxW in a test blocking the run | medium | mitigate | Autouse `_no_real_windows_box` in `tests/conftest.py` (records and fails at teardown); `show_box` looked up at call time; meta-test | closed |
| T-20-03 | Tampering | the ctypes call taking outside arguments | low | mitigate | Constant title, flags and owner; text from constants and `version_info[:3]`; every failure swallowed; the exact call pinned by a test | closed |
| T-20-04 | Information disclosure | the message naming the running Python version | low | accept | See Accepted Risks Log AR-20-01 | closed |
| T-20-05 | Tampering | the annotation gate weakened | medium | mitigate | `Format.VALUE`, `except Exception`, `MIN_OBJECTS` and the empty-walk test; meta-test over 14 kinds of unbound name including cached functions (review fix WR-01, 06550c9) | closed |
| T-20-06 | Tampering | throwaway test modules leaking into other tests | low | mitigate | `_load` writes to `tmp_path`, `syspath_prepend` undone at teardown, `sys.modules.pop` in `finally` | closed |
| T-20-07 | Tampering | tree removal behaving differently after the branch removal | low | mitigate | Only the pre-3.12 `onerror` branch removed; callbacks and link/boundary checks unchanged; `test_fsutil` | closed |
| T-20-08 | Tampering | Severity text or saved-scan values changing with the base class | medium | mitigate | `Severity(StrEnum)`, same values; `tests/test_models.py::test_severity_text_is_its_value_everywhere` (str, format, json, pickle, hash and more) | closed |
| T-20-09 | Tampering | dependency confusion through the new pyproject metadata | medium | mitigate | No new package; exact-pin agreement test against both requirements files; no `[build-system]`; User Guide now installs from `requirements.txt` | closed |
| T-20-10 | Information disclosure | workstation detail in the new doc or pyproject text | medium | mitigate | `test_docs_hold_no_workstation_path`, no `@` in pyproject; tree and history scan clean | closed |
| T-20-11 | Information disclosure | old interpreter path or scratch path in a tracked file or the SUMMARY | medium | mitigate | 20-05-SUMMARY names only `Python 3.11.3` and `<temp>/kicad-libmgr-20-05/`; no scratch file tracked; history scan clean | closed |
| T-20-12 | Denial of service | the executor's old-interpreter run showing a real box | low | mitigate | The scratch script loads the entry under another name and calls `require(box=shown.append, exit_with=codes.append)`; only the owner started the entry directly (20-05 Task 3, PASS) | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

### Unregistered flags (informational, non-blocking)

- **UF-1 (low, not new in this phase):** `pyproject.toml` has no `[build-system]`, so a `pip install .` (which no doc, guide or CI step asks for) would fetch pip's default build backend unpinned. Note for Phase 21 if packaging is added.

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-20-01 | T-20-04 | The old-Python message names only the running interpreter's version (major.minor.micro) and the required 3.14, on the user's own console and box; no path, user name or interpreter location (checked in `_pyversion.py`). Low severity, local desktop app. | Plan 20-01 (accept disposition), confirmed by the security audit | 2026-12-05 |

*Accepted risks do not resurface in future audit runs.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-05 | 13 | 13 | 0 | gsd-security-auditor (ASVS L1, block_on high), after the review fixes in 06550c9; tree and history scan clean |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-05
