# Phase 21: Windows Installer and Release - Pattern Map

**Mapped:** 2026-12-05
**Files analyzed:** 33 (new and modified)
**Analogs found:** 27 / 33 (the six NSIS, spec, requirements-build and generated files have no in-repo analog; use RESEARCH.md)

All analog paths below were read in this pass and are tracked source files.

## Line endings (edit rules)

Counted CRLF vs LF lines. CRLF files are edited with the Edit tool only (never rewritten whole, never through a script that normalises endings). New files: use LF unless noted (the new files have no existing convention; `.gitattributes` is not relied on).

| CRLF (Edit tool only) | LF |
|---|---|
| `kicad_lib_manager/main_window.py`, `startup.py`, `scan_cache.py`, `gitops.py`, `collection.py`, `widgets/help_dialog.py` | `kicad_lib_manager/catalog/githubapi.py`, `app_icon.py`, `procs.py`, `widgets/catalog_dialog.py` |
| `kicad_lib_manager.py` (the root entry) | `tests/test_menu_regroup.py`, `tests/test_catalog_layering.py`, `tests/test_catalog_dialog.py` |
| `tests/conftest.py`, `test_layering.py`, `test_ci_workflow.py`, `test_main_window.py`, `test_main_window_root.py`, `test_startup.py`, `test_scan_cache.py`, `test_gitops.py`, `test_help_dialog.py`, `test_docs_split.py`, `test_skip_budget.py`, `tests/README.md` | |
| `scripts/check_skip_budget.py`, `scripts/prepublish_scan.py`, `.github/workflows/ci.yml`, `pyproject.toml`, `.gitignore`, `CLAUDE.md`, `README.md`, `requirements.txt`, `requirements-dev.txt`, `LICENSE` | |

`scripts/make_app_icon.py` and `tests/test_app_icon.py` were not counted; check before editing (they are only analogs here, not edited).

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `kicad_lib_manager/_version.py` (new) | config | none (constant) | `kicad_lib_manager/_pyversion.py` (stdlib leaf) | role-match |
| `kicad_lib_manager/_build_info.py` (generated, ignored) | config | build-time write | none (spec in RESEARCH Pattern 1) | none |
| `kicad_lib_manager/release_check.py` (new) | service | request-response (HTTPS GET) | `kicad_lib_manager/catalog/githubapi.py` | exact |
| `kicad_lib_manager/running_marker.py` (new) | utility | event (OS handle) | `kicad_lib_manager/app_icon.py` (win32-only, silent on failure) | role-match |
| `kicad_lib_manager/selftest.py` (new) | utility | batch/transform | `startup.start_window` + `tests/startup` fixtures | partial |
| `kicad_lib_manager/resources/notices/*` (new) | resource | file | `kicad_lib_manager/resources/app_icon.*` | partial |
| `kicad_lib_manager.py` (modify, CRLF) | entry | request-response | itself | exact |
| `kicad_lib_manager/scan_cache.py` (modify, CRLF) | service | file-I/O | itself (`_code_signature`) | exact |
| `kicad_lib_manager/gitops.py` (modify, CRLF) | service | request-response | itself (`find_git`) | exact |
| `kicad_lib_manager/collection.py` (modify, CRLF) | service | none | itself (`APP_DIR`, line 28) | exact |
| `kicad_lib_manager/main_window.py` (modify, CRLF) | controller | event-driven | itself (`_start_catalog_check`, `_on_about`, Help menu) | exact |
| `kicad_lib_manager/widgets/catalog_dialog.py` (modify, LF) | component | none | itself (`CATALOG_TITLE`, line 55) | exact |
| `kicad_lib_manager/widgets/help_dialog.py` (modify, CRLF) | component | none | itself (lines 81, 1226 titles) | exact |
| `scripts/build_installer.py` (new) | script | batch | `scripts/check_skip_budget.py` (argparse, `main(argv)`, exit codes) | role-match |
| `scripts/check_installer.py` (new) | script | batch | `scripts/check_skip_budget.py` | role-match |
| `packaging/kicad_lib_manager.spec`, `installer.nsi`, `detect.nsh`, `version_info.py` (new) | config | build | none | none |
| `requirements-build.txt` (new) | config | none | `requirements-dev.txt` (pins, matched by a test) | role-match |
| `.github/workflows/release.yml` (new) | config | CI | `.github/workflows/ci.yml` | exact |
| `.gitignore` (modify, CRLF) | config | none | itself | exact |
| `tests/test_release_check.py` (new) | test | request-response | `tests/test_catalog_githubapi.py` | exact |
| `tests/test_release_workflow.py` (new) | test | text | `tests/test_ci_workflow.py` | exact |
| `tests/test_build_installer.py`, `tests/test_check_installer.py` (new) | test | script | `tests/test_skip_budget.py` | exact |
| `tests/test_installer_text.py` (new; reads `installer.nsi`) | test | text | `tests/test_ci_workflow.py` | role-match |
| `tests/test_version.py` (new) | test | text | pin-match test for `requirements*.txt` (grep `tomllib` in `tests/`) | role-match |
| `tests/test_selftest.py`, `tests/test_running_marker.py` (new) | test | request-response | `tests/test_startup.py` | role-match |
| `tests/conftest.py` (modify, CRLF) | test config | none | `_no_addon_list_network` (line 470) | exact |
| `tests/test_layering.py` (modify, CRLF), `tests/test_catalog_layering.py` (modify, LF) | test | AST | themselves | exact |
| `tests/test_menu_regroup.py` (modify, LF) | test | menu | itself | exact |
| `tests/test_main_window.py`, `test_main_window_root.py`, `test_catalog_dialog.py`, `test_help_dialog.py` (modify) | test | title/About pins | themselves | exact |
| `tests/test_scan_cache.py`, `test_gitops.py`, `test_startup.py` (modify) | test | unit | themselves | exact |
| `CLAUDE.md`, `README.md`, `tests/README.md` (modify, CRLF) | doc | none | themselves | exact |

## Pattern Assignments

### `kicad_lib_manager/release_check.py` (service, request-response)

**Analog:** `kicad_lib_manager/catalog/githubapi.py` (LF). Copy the structure: module docstring that states "no token, generic User-Agent, body cap, never raises, Qt-free"; injected opener; same-host redirect handler; `_default_opener` returning `(status, body)` and turning `HTTPError` into an answer.

**Opener and redirect pattern** (githubapi.py lines 47-70):
```python
class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not isinstance(newurl, str) or not newurl.startswith(_API_PREFIX):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def _default_opener(request, timeout) -> tuple[int, bytes]:
    try:
        with _build_opener().open(request, timeout=timeout) as response:
            return response.status, response.read(MAX_API_BYTES + 1)
    except urllib.error.HTTPError as e:
        return e.code, b""
```

**Request and error mapping** (lines 118-138): build `urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "kicad-lib-manager"}, method="GET")`, call `(opener or _default_opener)(request, timeout)`, and catch `TimeoutError/socket.timeout`, `urllib.error.URLError`, `(OSError, ValueError)`. Release check differs: every failure returns `None` (silent, D-03), 404/403/429 included.

**Parse pattern** (lines 76-100): `len(body) > MAX` refuse, `json.loads(body.decode("utf-8"))` with `except (ValueError, RecursionError)`, `isinstance(data, dict)`, type-check each field. Add `draft is False`, `prerelease is False`, `re.fullmatch(r"v?\d{1,4}\.\d{1,4}\.\d{1,4}", tag)`; build the page URL from the tag, never from the response; compare int tuples.

Imports: stdlib only plus nothing from the package (it may import `_version`). Keep it top level (not in `catalog/`).

### `kicad_lib_manager/running_marker.py` (utility, event)

**Analog:** `kicad_lib_manager/app_icon.py` (LF, 67 lines, sets the AppUserModelID, win32-only). Read it for the "return silently on non-Windows or failure" shape (`sys.platform == "win32"` guard, `ctypes` call inside try). Use RESEARCH "App-side mutex" code for the body. Module-level handle, never closed. Register in `test_layering.ALLOWED` as `set()`.

### `kicad_lib_manager/_version.py` (config)

**Analog:** `kicad_lib_manager/_pyversion.py` (stdlib only, no package imports; listed in `ALLOWED` with `set()`). One line `__version__ = "3.0.0"`. Add to `test_layering.ALLOWED` as `"_version": set()`.

### `kicad_lib_manager.py` (entry, CRLF, Edit only)

**Current** (the whole body, lines 10-23):
```python
import sys

from kicad_lib_manager import _pyversion

def main():
    _pyversion.require()  # before anything of the app is imported
    from kicad_lib_manager.startup import run

    sys.exit(run(sys.argv))
```
Add, before `_pyversion.require()`, the frozen PATH strip (RESEARCH Pattern 3; stdlib only, so it may live in `_pyversion.py` or a new stdlib-only leaf, which keeps the old-Python message working). After `require()`: create the running marker, then `if "--selftest" in sys.argv:` import and run `selftest`, else `run(sys.argv)`. Keep the docstring usage block updated.

### `kicad_lib_manager/scan_cache.py` (modify, CRLF)

**Analog:** itself, lines 258-277. Replace `_code_signature` body with the frozen branch (RESEARCH Pattern 2); keep `@functools.lru_cache(maxsize=None)`, add `import sys`. Important: `_scan_code_files` follows `from . import x`, so import `_build_info` through `importlib.import_module` inside the frozen branch. `_code_signature_of(package)` (lines 258-267) is what the build script calls to compute `SCAN_CODE_HASH`. Callers at line 499 and the add-on store (lines ~642-720) refuse an empty code, so the frozen value must be non-empty.

### `kicad_lib_manager/gitops.py` (modify, CRLF)

**Analog:** itself, `find_git` lines 79-91:
```python
def find_git(repo_root, *, which=None):
    found = (which or shutil.which)("git")  # looked up per call, so a test can replace shutil.which
    if not found:
        return Issue(Severity.WARNING, "git.not_found", "git was not found on PATH")
    path = Path(found).resolve()
    ...inside-repo refusal...
```
Add the registry and Program Files fallback after `which` fails and only when no `which` was injected (RESEARCH Pattern 6). `gitops` may import only `models` and `procs` (test_layering), so `winreg`/`os` are stdlib and fine. The fallback must be a separate module-level function so `conftest.py` can stub it (see below).

### `kicad_lib_manager/collection.py` (modify, CRLF)

`APP_DIR = Path(__file__).resolve().parent.parent` (line 28), used as default in lines 417 and 541. Frozen it must be `Path(sys.executable).parent`. Edit the constant only; keep the parameter defaults.

### `kicad_lib_manager/main_window.py` (modify, CRLF, Edit only)

**Analog for the background checks:** `_start_catalog_check` (lines 3971-4030). Copy the seam: sequence counter, `self._closing` guard, `run_in_background(work, on_done, on_failed, name=...)`, ignore stale answers, log-only result.
```python
self._catalog_check_seq += 1
seq = self._catalog_check_seq
self._catalog_check = run_in_background(
    work,
    lambda states: self._on_catalog_check_done(seq, states),
    lambda text: self._on_catalog_check_failed(seq, text),
    name="catalog-startup-check",
)
...
def _on_catalog_check_done(self, seq, states):
    if seq != self._catalog_check_seq or self._closing:
        return
    ...
    self._log.log(line, "info")
```
Three new checks, same shape: (a) Git gate at start: `catalog_ops.net_status(root)` in `work`, on `refusal` log one `"warning"` line with the git-scm download URL, no dialog; (b) release check: `release_check.latest_release()` then `newer_than`, on a result log `"info"` `KiCad Library Manager {x.y.z} is available on GitHub.` and show the Help item; failures silent (on_failed does nothing, unlike the catalog's bug-warning). Add the seq and task attributes next to lines 668-674; call both after the first scan start (not in the constructor path that blocks) and cancel in `closeEvent` next to `_stop_catalog_check()` (line ~4467).

**Help menu** (lines 880-897): User Guide action, `addSeparator()`, About action, `QAction("&About", self)`, `setToolTip/setStatusTip` with `APP_TITLE`. Add `Download Version x.y.z...` hidden (`setVisible(False)`) between them; mnemonic must not be U or A (test pins `"Help": ["U", "A"]`, test_menu_regroup line 79). `QDesktopServices.openUrl(QUrl(page))` is already imported.

**APP_TITLE** (line 79): `APP_TITLE = "KiCad External Lib Manager"` becomes `"KiCad Library Manager"`. It feeds the window title (line 1250), tooltips and About.

**About** (lines 4378-4391), current:
```python
about = QMessageBox(self)
about.setWindowModality(Qt.WindowModality.WindowModal)
about.setWindowTitle(f"About {APP_TITLE}")
about.setTextFormat(Qt.TextFormat.RichText)
about.setText(f"<h3>{APP_TITLE} v1.0</h3>" ... 'github.com/sylvanoMTL/kicad_libraries' ...)
about.exec()
```
Change: version from `_version`, repository link to `github.com/sylvanoMTL/kicad-lib-manager`, MIT line, Qt/PySide6 LGPL line, a Licences... button (`about.addButton(...)`). The tests that call `_on_about` are in `tests/test_main_window.py` around lines 2380 and 2411 (`"about": w._on_about`, `_run_dialog_beside_the_guide`).

### `kicad_lib_manager/widgets/catalog_dialog.py` (LF) and `help_dialog.py` (CRLF)

Old name appears at `catalog_dialog.py:55` (`CATALOG_TITLE = "Library Catalog - KiCad External Lib Manager"`), `help_dialog.py:81` (`<b>KiCad External Lib Manager</b> automates...`) and `help_dialog.py:1226` (`"User Guide — KiCad External Lib Manager"`). D-02 keeps internal identifiers (`KiCadExtLibManager` org, AppUserModelID).

### Tests that pin the old title (grep result)

`tests/test_catalog_dialog.py:124` (LF), `tests/test_main_window_root.py:115` and `:257` (CRLF), plus `CLAUDE.md` line 57 (CRLF, "The window title is `<folder name> - KiCad External Lib Manager`"). Also check `tests/test_help_dialog.py` and `test_docs_split.py` for the old name in help text pins before editing.

### `scripts/build_installer.py` and `scripts/check_installer.py` (script, batch)

**Analog:** `scripts/check_skip_budget.py`: module docstring with Usage and exit codes, `argparse`, `main(argv: Sequence[str] | None = None) -> int`, a small exception class that `main` turns into an exit code, `if __name__ == "__main__": sys.exit(main())`.
```python
import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

class BudgetError(Exception):
    """The junit file cannot be used; main() reports it and exits 2."""
```
Stdlib only, no PySide6 at import (the icon script is the counter-example: it imports PySide6, so do not copy that). `check_installer.py` is CI-only (uses `winreg`); import it lazily so tests on any OS can load the module.

### `tests/test_build_installer.py` (test, script)

**Analog:** `tests/test_skip_budget.py` and `tests/test_app_icon.py`. Load the script by path (a `scripts` package could be shadowed):
```python
SCRIPT = REPO_ROOT / "scripts" / "check_skip_budget.py"

def _load_script():
    spec = importlib.util.spec_from_file_location("check_skip_budget", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_skip_budget"] = module
    spec.loader.exec_module(module)
    return module
```
`from runfixtures import REPO_ROOT` is the shared constant. Test the pure functions (sha256 sidecar line `<64 hex>  <name>\n`, version read, build-info text), never run PyInstaller or makensis.

### `.github/workflows/release.yml` (config, CI)

**Analog:** `.github/workflows/ci.yml` (CRLF, 43 lines). Reuse: `permissions: contents: read` at top, `runs-on: windows-latest`, `timeout-minutes: 30`, first step `git config --global core.autocrlf false`, `actions/checkout@v7`, `actions/setup-python@v7` with `python-version: "3.14"`, `pip install -r requirements-dev.txt`, `python -m pytest`. No `secrets.`, no `pull_request_target`; every `uses:` is `actions/<name>@v<N>`. Only the release job gets `contents: write`. The new text test forbids differently from `test_ci_workflow` (which forbids any `write` in ci.yml), so keep the tests separate.

### `tests/test_release_workflow.py` (test, text)

**Analog:** `tests/test_ci_workflow.py` (CRLF). Copy helpers whole: `_text()` (strips comment lines), `_position(text, needle)` (exactly once), `_steps`, `_step_with`. Copy `test_nothing_risky` loop:
```python
for line in text.splitlines():
    if "uses:" in line:
        assert re.search(r"uses: actions/[a-z-]+@v\d+\s*$", line), line
```
and `test_step_order` style (`a < b < c` positions). Assert triggers (`tags: ["v*"]`, `workflow_dispatch`), one `contents: write`, NSIS version pinned, tag-equals-version check, `--verify-tag`. Note: the read uses `read_text(encoding="utf-8")` plus `splitlines()`, so CRLF is harmless.

### `tests/conftest.py` (modify, CRLF, Edit only)

**Analog:** `_no_addon_list_network` (line 470-484), same file:
```python
@pytest.fixture(autouse=True)
def _no_addon_list_network(monkeypatch):
    import urllib.error
    from kicad_lib_manager.catalog import addons
    def offline(request, timeout, limit):
        raise urllib.error.URLError("the tests use no network")
    monkeypatch.setattr(addons, "_default_opener", offline)
```
Add the same for `release_check._default_opener` (signature `(request, timeout)`, like githubapi's, not addons'). `_no_package_network` follows at line 487; read it before adding, to see what it already blocks. Also add an autouse stub of the new `gitops` registry fallback so tests that inject `which=lambda n: None` do not find the dev machine's Git (RESEARCH Pattern 6).

### `tests/test_layering.py` (modify, CRLF) and `tests/test_catalog_layering.py` (LF)

`ALLOWED` dict (test_layering lines 14-55): each entry is `"module": {allowed package-internal imports}`, with a one-line comment above naming the phase. Add `"_version": set()`, `"release_check": set()` (or `{"_version"}`), `"running_marker": set()`. Also add the modules to `_CODE` (the import list at lines 59-68) so the no-Qt subprocess check covers them. `test_catalog_layering.py` line 93: `NETWORK_MODULES = ("catalog.gitnet", "catalog.githubapi", "catalog.addons", "catalog.pcm_download")` and its loop at line 277 are keyed on `catalog.*`; `release_check` is top level, so add a small AST test (or a separate tuple) rather than a string in this tuple, and read how line 277 builds paths before choosing.

### `tests/test_menu_regroup.py` (modify, LF)

Pins: expected menu rows list (lines 30-53 has `"Help > User Guide"`, `"Help > ---"`, `"Help > About"`), mnemonics (`"Help": ["U", "A"]`, line 79), `ENABLED_DURING_SCAN` (line ~254), and a docs check against the CLAUDE.md `Menu Bar` bullet (lines 503-546, `MENU_BAR_BULLET`). A hidden action means the visible rows are unchanged; decide whether the helper that walks menus skips invisible actions, and test the shown state in a new test. If CLAUDE.md's Help bullet changes, the docs check reads it.

### `.gitignore` (modify, CRLF)

Add `build/`, `dist/`, `build-env/`, `kicad_lib_manager/_build_info.py`. Existing style: comment line above each group (`# Local tool checkout files`).

### `requirements-build.txt` (new)

**Analog:** `requirements-dev.txt` (pins; a test matches `pyproject.toml` pins to the requirements files, see CLAUDE.md "a test checks it"). If that test globs `requirements*.txt`, check it before adding the new file.

## Shared Patterns

### Background check, log-only
**Source:** `main_window.py` 3971-4030 (above). Apply to the Git warning and the release check. Silent on failure; one log line; no dialog; ignore when `self._closing`; stale answers dropped by sequence number.

### Qt-free network module
**Source:** `catalog/githubapi.py` (docstring, constants, `_default_opener`). Apply to `release_check.py`. Test with fake openers, never the network; the autouse conftest fixture makes any missed call raise `URLError`.

### Scripts with tests
**Source:** `scripts/check_skip_budget.py` + `tests/test_skip_budget.py` (load by path, `main(argv)` returns the exit code, `capsys` for output). Apply to both new scripts.

### Text tests of YAML and installer scripts
**Source:** `tests/test_ci_workflow.py` helpers. Apply to `release.yml` and `installer.nsi`; strip comment lines first (NSIS comments are `;` and `#`) so a commented line cannot satisfy a check.

### Child processes
**Source:** `procs.run_process()` (CREATE_NO_WINDOW). The new Python code starts no process (mutex via `ctypes`, release check via `urllib`); the build script is a developer tool and may use `subprocess` (it is outside the package, so the "only procs starts a process" rule for the package is untouched; confirm the rule's test scans only `kicad_lib_manager/`).

### Plain-language user text
No workstation paths or e-mail addresses in notices, installer pages, release notes or code. `scripts/prepublish_scan.py --tree --history` blocks pushes that carry them; planning files must not name absolute paths either.

## No Analog Found

| File | Role | Reason |
|---|---|---|
| `packaging/installer.nsi`, `packaging/detect.nsh` | config | No NSIS in the repo; use RESEARCH Pattern 5 and "NSIS detection functions" |
| `packaging/kicad_lib_manager.spec`, `packaging/version_info.py` | config | No PyInstaller in the repo; use RESEARCH "Spec" example |
| `kicad_lib_manager/_build_info.py` | generated | Written by the build script; RESEARCH Pattern 1 and "Build info writer" |
| `kicad_lib_manager/selftest.py` | utility | Closest are `startup.start_window` (line 229, takes `argv`, `environ`, injectable `chosen`, `kicad`, `first_run`) and `startup.apply_scratch_root` (line 55); follow RESEARCH Pattern 9 (seed the footprint folder first so no `QFileDialog` opens) |
| `resources/notices/*.txt` | resource | Plain text files; fetch per RESEARCH Pattern 10 |

## Metadata

**Analog search scope:** `kicad_lib_manager/`, `kicad_lib_manager/catalog/`, `kicad_lib_manager/widgets/`, `tests/`, `scripts/`, `.github/workflows/`, root config files.
**Pattern extraction date:** 2026-12-05
