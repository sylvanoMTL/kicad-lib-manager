# Phase 21: Windows Installer and Release - Research

**Researched:** 2026-12-05
**Domain:** Windows packaging of a PySide6 desktop app (PyInstaller onedir, NSIS per-user installer, GitHub Actions release, GitHub release check)
**Confidence:** HIGH for the freeze, the frozen behaviour and the NSIS detection pieces (measured in a spike this session); MEDIUM for installer behaviour that could only be compiled, not run (upgrade, uninstall, silent exit codes); MEDIUM for LGPL compliance wording (no authoritative Qt page found)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### The app's name in Windows (owner 2026-12-05)
- **D-01:** The app is called **KiCad Library Manager** everywhere the user sees a name: the Start menu shortcut, Apps & features (DisplayName), the installer's pages, the installer file (`KiCad-Library-Manager-<version>-setup.exe`) and the window title (`<folder name> - KiCad Library Manager`, replacing `KiCad External Lib Manager`; `APP_TITLE` in `main_window.py`, About, the catalog window and every test or doc that pins the old title, CLAUDE.md included). The old-Python box already uses this name.
- **D-02:** Internal identifiers stay as they are so nobody loses state: the settings folder and QSettings org `KiCadExtLibManager` (settings.ini, saved scans, backups), the AppUserModelID `KiCadExtLibManager.App`, and the repository / package name `kicad-lib-manager`. Only displayed names change.

#### New-version notice (PKG-06, owner 2026-12-05)
- **D-03:** At each start the app checks the GitHub releases of the tool repository (`sylvanoMTL/kicad-lib-manager`, latest non-draft, non-prerelease) in the background, never on the GUI thread and never blocking the start. Offline, rate-limited or any failure: silent (nothing logged). When a newer version than the running one exists: one info log line (for example `KiCad Library Manager 3.1.0 is available on GitHub.`) and the Help menu gets an item `Download Version 3.1.0...` that opens the release page in the browser. Nothing is downloaded or installed, no dialog opens (background messages stay log-only, as for the catalog's `(n updates)`). Same version or older: nothing shown. The check works the same in the source app and the installed app.

#### Git missing at start (PKG-03, owner 2026-12-05)
- **D-04:** When the app starts and Git is not found (or is too old for the catalog), it logs one amber warning line at start that says what needs Git (the catalog downloads, the Commit steps) and names the download page `https://git-scm.com/download/win`. No dialog. The buttons and steps that need Git keep their existing behaviour (disabled with the reason as tooltip in the catalog; the Commit step's own message). The installer's own Git page (explain, link the download, let the user continue) stays as decided in research.

#### Clean-machine test (owner 2026-12-05)
- **D-05:** The hand test before the first release runs in a **new local Windows user account on the owner's PC**: no per-user Python, no app settings, no KiCad settings in that profile. It covers: install, start from the Start menu, first-run window, a scan, the User Guide, an import, no console window flashing, upgrade in place with a second build, uninstall leaving settings and the collection, SmartScreen's warning as documented. Git stays installed machine-wide there, so the installer's "Git missing" page and the app's D-04 line are checked in the automated build on GitHub Actions (the installer and the frozen app run with Git hidden) and by tests, not by hand.

#### Carried forward (decided before this phase)
- **D-06:** PyInstaller onedir from a committed spec, no onefile, no UPX, PySide6-Essentials; Nuitka only if PyInstaller fails the spike (research D8).
- **D-07:** Unsigned; the README and the release notes describe the SmartScreen warning and how to get past it (D15; SignPath is FUT-02).
- **D-08:** NSIS per-user (`RequestExecutionLevel user`, `$LOCALAPPDATA\Programs\KiCad Library Manager`), Start menu shortcut, registered uninstaller, upgrade in place (asks to close a running app), silent `/S`, advisory Git check (PATH, HKCU and HKLM `GitForWindows` InstallPath with `SetRegView 64`, Program Files), no bundled Git, never writes KiCad settings or creates a collection. The uninstaller removes the program folder and its own registry keys only, and asks (default No) before removing the app's settings; it never offers to delete a library collection.
- **D-09:** Child processes (git, kicad-cli, tasklist) already go through `procs.run_process()` with `CREATE_NO_WINDOW`; the frozen app keeps that.

### Claude's Discretion
- Desktop shortcut: an installer checkbox, off by default. A "Start KiCad Library Manager" tick on the finish page, on by default.
- The version single source (`_version.py` or reading `pyproject.toml` at build time), the build stamp, the frozen-aware saved-scan signature (must be non-empty when frozen), `--selftest`, the spec layout, the local build command (a script under `scripts/`), and the release workflow layout.
- About: shows the running version (not the hard-coded `v1.0`), the tool repository (`github.com/sylvanoMTL/kicad-lib-manager`, not the library collection), the MIT licence and the Qt/PySide6 LGPL notices shipped with the app.
- How the update check compares versions and how it is tested offline (fake responses, no network in tests).

### Deferred Ideas (OUT OF SCOPE)
None raised in this discussion. (Out of phase per the phase boundary: code signing (D15, FUT-02), an all-users install, a bundled Git, the installer writing KiCad settings or creating a collection, automatic updates, the two pending path-variable todos.)
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PKG-01 | One local command builds the frozen app (PyInstaller onedir) and the NSIS installer | Spike: Essentials-only onedir builds in about 56-59 s, NSIS compiles in 31-47 s; `scripts/build_installer.py` design, `requirements-build.txt` pins, committed spec (sections Standard Stack, Architecture, Code Examples) |
| PKG-02 | Per-user installer, Start menu shortcut, uninstaller, upgrade in place, never deletes settings or the collection | Compiled installer prototype (asInvoker manifest verified), VersionCompare semantics verified, mutex running-app check verified, uninstaller design with `/SD IDNO`, real data locations verified (settings in APPDATA, backups in LOCALAPPDATA) |
| PKG-03 | Installer checks Git, explains and links download, continues; the app checks again at startup | NSIS `DetectGit` verified on PATH, HKLM (64-bit view) and Program Files branches; `SetRegView 64` necessity verified; D-04 start line via `catalog.ops.net_status`, verified in the frozen app with Git hidden |
| PKG-04 | Frozen app behaves like the source app: saved scan reused, no console flash, User Guide opens, imports run | Frozen `--selftest` prototype passed twice (second start reuses the saved scan), all 113 package modules import in the frozen build, PATH pollution found and a fix verified |
| PKG-05 | A `v*` tag builds the installer in GitHub Actions and attaches it to the release with a SHA-256 | Runner facts verified (no NSIS on windows-latest, choco `nsis` 3.13.0 exists, `gh` preinstalled), two-job least-privilege workflow, tag equals version check |
| PKG-06 | The app checks GitHub releases and says when a newer version exists, no automatic install | API behaviour verified (currently 404, limit 60/h), parser and comparison prototype tested with fakes, background and menu wiring pattern from the catalog check |
| PKG-07 | Qt/PySide6 LGPL notices ship with the app and are shown in About | The wheels' dist-info carry only the Qt commercial stub, so the LGPL text must be added by the project; notice list, source URLs verified, About design |
</phase_requirements>

## Summary

The spike answers the roadmap's research flag in favour of the planned route: **PyInstaller 6.22.3 onedir with PySide6-Essentials 6.12.0 and no UPX works on Python 3.14**. A scratch build of the app package built in 56-59 s, started, scanned a tiny collection, reused the saved scan on a second start, opened the User Guide, found the app icon, ran git and exited 0 with offscreen Qt. Nuitka is not needed. The Essentials-only build is 104 MB (43 MB zipped) against 124 MB (52 MB) for a build in a venv with the full `PySide6` meta-package (the PyInstaller hook then also collects the PDF and virtual-keyboard plugins and their Qt DLLs). Dropping the 19.7 MB software OpenGL DLL and the Qt translations gives 70 MB and a 21.6 MB NSIS installer (29.7 MB without the trim). The existing quick test suite also passes against an Essentials-only venv (6400 passed, 4 skipped; the one failure is the dev-environment pin test, which asks for the `PySide6` meta-distribution and does not concern the build venv).

Four things the plans must handle that no earlier research had measured: (1) the frozen app has **no `.py` files**, so `_code_signature()` is empty; the fix verified in the spike is a hash computed from the source tree at build time and stored in a generated `_build_info.py`, which makes the saved scan reusable across processes; (2) PyInstaller **prepends `<install>\_internal\PySide6` and `<install>\_internal` to PATH**, so every child process (git, kicad-cli, tasklist) inherits them; stripping those two entries at the top of `main()` passed the whole selftest; (3) the **wheel dist-info ships only `LicenseRef-Qt-Commercial.txt`**, so the LGPL-3.0 text and a notice file must be added by the project; (4) **backups live in `%LOCALAPPDATA%\KiCadExtLibManager\backups`**, not beside the settings in `%APPDATA%`, so the uninstaller's "remove settings" question has two folders. Also verified: a named mutex the app creates is seen by NSIS's System plugin (`OpenMutexW`), including from the frozen exe; Qt window class names are version-bearing and not unique, so FindWindow is the worse choice.

**Primary recommendation:** Build with PyInstaller 6.22.3 onedir from a committed spec in a dedicated pinned build venv (PySide6-Essentials 6.12.0), freeze the existing root script as the entry (the name clash with the package folder was tested and is harmless), add a `--selftest` mode that CI runs against the frozen exe and the installed copy, create a `Local\KiCadLibraryManager.Running` mutex at start for the installer's running-app check, and release with two jobs (build with read-only token, publish with `gh release create` and `contents: write`).

## Project Constraints (from CLAUDE.md)

- Python 3.14 minimum, standard python.org CPython (not MSYS2); the project interpreter is `env\Scripts\python.exe`; in Git Bash `python` is a different MSYS2 Python without PySide6.
- Tests: `.\env\Scripts\python.exe -m pytest` (quick, parallel, the GSD gate); tests never use the network (a conftest autouse fixture replaces the opener of each network module: add one for the release check), never open a real modal dialog, never read the real KiCad config or the real app settings; a test that creates a real git repository must be `@pytest.mark.slow`; skip budget of 10.
- Dialog rules: background messages stay in the log and never open a dialog (D-03, D-04 follow this); `MainWindow._notify` is the only caller of `notify.show_outcome`.
- Layering tests: `tests/test_layering.py` lists foundation modules with their allowed internal imports; `tests/test_catalog_layering.py` keeps the commit path away from every network module. New modules must be registered or kept out of those scopes.
- Docs tests pin phrases of `CLAUDE.md` and the User Guide: the title change (D-01) must update both together with the tests.
- Line endings: the working tree mixes CRLF and LF files (`main_window.py`, `catalog_dialog.py`, `help_dialog.py`, `scan_cache.py`, `gitops.py`, `procs.py`, `collection.py`, `startup.py`, `CLAUDE.md`, `README.md`, `pyproject.toml`, `ci.yml` and most tests are CRLF; `_pyversion.py` and `scripts/make_app_icon.py` are LF). Edit existing files with the Edit tool only; write new files as LF.
- Before a push: `scripts/prepublish_scan.py --tree --history` (hook and CI run it). Build output (`build/`, `dist/`, the build venv, the generated `_build_info.py`) must be git-ignored, otherwise the tree scan reads it.
- CI: `ci.yml` stays the test workflow; actions are pinned by major tag (`test_ci_workflow.py` demands `uses: actions/<name>@v<digits>`); new workflow gets its own text test in the same style.
- Never add `Claude-Session:` lines; new `.planning` files must not contain absolute drive-letter paths written as file references (a memory note says the push scan blocks them; use `<repo>` style placeholders).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Freezing the app (spec, hooks, data files) | Build tooling (`packaging/`, `scripts/`) | CI | Pure build step; the app code only gains `sys.frozen` branches (signature, PATH, APP_DIR) |
| Frozen saved-scan signature | App service (`scan_cache`) | Build script (writes `_build_info.py`) | The scan cache owns "is the code the same"; the build step supplies the value |
| Running-app marker (mutex) | App process (tiny Qt-free module) | Installer (reads it) | The app must create it; the installer only observes |
| Per-user install, upgrade, uninstall, Git page | Installer (NSIS) | CI install test | Needs no app code; registry and files only |
| Git detection at install time | Installer | App (`gitops.find_git`) | Both must agree, so the app gains the same registry and folder fallbacks |
| Git detection and warning at app start (D-04) | App (`gitops`, `catalog.ops.net_status`, MainWindow log) | none | Background check, log line only |
| Release check (D-03) | App service (new Qt-free `release_check`) | MainWindow (thread start, menu item, log line) | Network lookup is a service; the window only displays |
| Version number | `_version.py` (app) | `pyproject.toml` (checked by a test), build script, release workflow | One hand-edited source, the rest verified against it |
| Licence notices | Tracked notice files in the package resources | About dialog, installer licence page, installed `licenses` folder | One source of truth, three consumers |
| Release publication | GitHub Actions release job | `gh` CLI | Least-privilege token only on the publishing job |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| PyInstaller | 6.22.3 (2026-09-12; `requires-python <3.16,>=3.8`) [VERIFIED: pypi.org JSON this session] | Freeze to onedir | Built and ran the app on Python 3.14.4 in 56-59 s [VERIFIED: spike]; bootloader exception allows any licence for the output [VERIFIED: its `COPYING.txt` read this session] |
| PySide6-Essentials | 6.12.0 (same as the app's `PySide6==6.12.0` pin) [VERIFIED: pip in the spike venv] | Qt runtime in the build venv | 20 MB smaller than the full meta-package build; quick suite passes on it [VERIFIED: spike] |
| shiboken6 | 6.12.0 (dependency of Essentials) [VERIFIED: pip list in the spike venv] | PySide6 runtime | Required |
| pyinstaller-hooks-contrib | 2026.10 (pulled in by PyInstaller; pin it) [VERIFIED: pip list in the spike venv] | Extra hooks | Reproducible builds |
| NSIS | 3.13.0 in CI (Chocolatey `nsis` 3.13.0, published 2026-09-27) [VERIFIED: community.chocolatey.org API]; 3.12 locally [VERIFIED: `makensis /VERSION` printed `v3.12`] | Installer | Scriptable per-user installer; the prototype compiles on 3.12 and the script must keep working on 3.13.0 |
| `gh` CLI | preinstalled on runners (2.106.0 per the image readme) [VERIFIED: runner-images readme] | Create the release | No third-party action needed |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `actions/checkout` | `@v7` (latest v7.0.1) [VERIFIED: GitHub API] | Checkout | Already used by `ci.yml` |
| `actions/setup-python` | `@v7` (latest v7.1.0) [VERIFIED: GitHub API] | Python 3.14 on the runner | Already used by `ci.yml` |
| `actions/upload-artifact` | `@v7` (latest v7.0.2) [VERIFIED: GitHub API] | Hand the installer from the build job to the release job | Two-job split |
| `actions/download-artifact` | `@v8` (latest v8.0.2) [VERIFIED: GitHub API] | Same | Two-job split |
| stdlib `winreg`, `ctypes`, `urllib.request`, `tomllib`, `hashlib` | 3.14 | Git fallback, mutex, release check, version test, SHA-256 | No new third-party runtime dependency (the app's only dependency stays PySide6) |
| altgraph 0.17.5, pefile 2024.8.26, pywin32-ctypes 0.2.3, packaging 26.4, setuptools 84.2.1 | as installed in the spike venv [VERIFIED: pip list] | PyInstaller's own dependencies | Pin them in `requirements-build.txt` so a rebuild is reproducible |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| PyInstaller | Nuitka 4.3.5 (84 MB, 5 min cold, measured in milestone research) | Only if PyInstaller output is flagged on the clean-user test; not needed now (D-06) |
| Build in a full `PySide6` venv | Essentials-only build venv | Full meta-package adds 20 MB of unused Qt DLLs and plugins to the bundle; keep the dev venv full, the build venv Essentials |
| Third-party release action (`softprops/action-gh-release`) | `gh release create` | The repo's CI test allows only `actions/*` actions; `gh` is preinstalled |
| Single build+release job | Two jobs (build read-only, release `contents: write`) | Split keeps the write token away from steps that run pip and PyInstaller |

**Installation (build venv, created by the build script; shown for the planner):**
```bash
py -3.14 -m venv build-env
build-env\Scripts\python.exe -m pip install -r requirements-build.txt
```

`requirements-build.txt` content (versions verified as installed together in the spike):
```
PySide6-Essentials==6.12.0
shiboken6==6.12.0
pyinstaller==6.22.3
pyinstaller-hooks-contrib==2026.10
altgraph==0.17.5
pefile==2024.8.26
pywin32-ctypes==0.2.3
packaging==26.4
setuptools==84.2.1
```

**Version verification:** PySide6-Essentials 6.12.1 and shiboken6 6.12.1 exist on PyPI (published 2026-12-01 per the legitimacy seam); the project pins 6.12.0 in `requirements.txt` and `pyproject.toml`, and the build must use the same version as the dev pin. Do not bump in this phase; a bump belongs with a dev-pin change plus a test run. [VERIFIED: pypi.org JSON]

## Package Legitimacy Audit

Seam used: `gsd-tools query package-legitimacy check --ecosystem pypi ...`. Every package came back **SUS**, with reasons `unknown-downloads` (the seam has no PyPI download counts: `weeklyDownloads` is null for all) and, for the packages whose latest release is under two weeks old, `too-new`. The age signal refers to the latest release, not the project. Established-project evidence was cross-checked against PyPI first-upload dates and pypistats.org weekly downloads.

| Package | Registry | Age (first upload) | Downloads (last week, pypistats) | Source Repo | Verdict | Disposition |
|---------|----------|--------------------|----------------------------------|-------------|---------|-------------|
| pyinstaller 6.22.3 | PyPI | 2012-09-28 | 2.7M | pyinstaller.org / github.com/pyinstaller | SUS (unknown-downloads) | Flagged - planner adds one checkpoint |
| pyinstaller-hooks-contrib 2026.10 | PyPI | 2020-04-12 | 2.7M | github.com/pyinstaller/pyinstaller-hooks-contrib | SUS (too-new, unknown-downloads) | Flagged |
| pyside6-essentials 6.12.0 | PyPI | 2022-03-29 | 1.5M | pyside.org (Qt project; already the app's runtime dependency as `PySide6==6.12.0`) | SUS (too-new, unknown-downloads) | Flagged |
| shiboken6 6.12.0 | PyPI | 2020-12-03 | 1.4M | pyside.org | SUS (too-new, unknown-downloads) | Flagged |
| altgraph 0.17.5 | PyPI | 2005-12-08 | 2.8M | altgraph.readthedocs.io | SUS (unknown-downloads) | Flagged |
| pefile 2024.8.26 | PyPI | 2016-03-28 | 2.2M | github.com/erocarrera/pefile | SUS (unknown-downloads) | Flagged |
| pywin32-ctypes 0.2.3 | PyPI | 2014-03-07 | 2.0M | github.com/enthought/pywin32-ctypes | SUS (unknown-downloads) | Flagged |
| packaging 26.4, setuptools 84.2.1 | PyPI | long established | not queried | PyPA | not checked through the seam (transitive of PyInstaller, listed for pinning only) | Pin only |
| NSIS 3.13.0 | Chocolatey `nsis` (moderated community repo) | 3.13.0 published 2026-09-27 | n/a | nsis.sourceforge.io | n/a (not a pip/npm package) | Pinned version in CI |

**Packages removed due to SLOP verdict:** none
**Packages flagged as suspicious (SUS):** all PyPI rows above. The verdict is a missing-statistics artefact of the seam, not a finding about the packages; the evidence above shows long-established, heavily used projects, and PySide6 is already the app's pinned runtime. Per protocol the planner still inserts **one** `checkpoint:human-verify` before the first install of `requirements-build.txt` (a single checkpoint covers the file). All names were taken from PyInstaller's own dependency list as resolved by pip in the spike (installed from PyPI), then checked against the registry; none came from a search result.

## Spike Results (measured this session)

Scratch folder `<temp>/kicad-libmgr-21-spike/`, throwaway venvs from `py -3.14` (Python 3.14.4), offscreen Qt, scratch library and scratch-root folders only, nothing written to `<repo>` except this file. [VERIFIED: all numbers below were measured in the spike]

| Build | Folder | Zipped (deflate) | NSIS installer (LZMA solid) | Build time | Selftest |
|-------|--------|------------------|-----------------------------|------------|----------|
| Full `PySide6` venv, onedir, no UPX | 124 MB | 51.8 MB | not built | 59 s | passed (2nd run reuses saved scan) |
| PySide6-Essentials venv, onedir, no UPX | 104 MB, 209 files | 43.1 MB | 29.7 MB (47 s compile) | 59 s | passed |
| Essentials + drop `opengl32sw.dll` (19.7 MB) and Qt translations (6.9 MB) | 70 MB | not measured | 21.6 MB (31 s compile) | 56 s | passed |

- Whole `--selftest` run of the frozen exe (build window, scan, saved-scan reuse check, guide, git): about 1 s.
- Excluding `PySide6.QtNetwork`/`QtSvg` modules saves only the two `.pyd` files; `Qt6Network.dll` and `Qt6Svg.dll` still ship (plugins and binary dependencies pull them). Not worth an exclude list; the package imports only `QtCore`, `QtGui`, `QtWidgets` (and `shiboken6`); `QtTest` appears only in tests. [VERIFIED: grep of imports]
- No hidden imports needed: the PyInstaller warn file lists only POSIX-only and optional stdlib modules; **all 113 modules of the package import inside the frozen build** (build script lists them into `_build_info.MODULES`, selftest imports each). The package has no `importlib.import_module`, `__import__` or `pkgutil` use. [VERIFIED: grep + frozen run]
- The only data the package reads from disk is `resources/app_icon.ico` (and `app_icon.png`) through `Path(__file__).resolve().parent / "resources"` (`app_icon.py:15`); the User Guide is embedded Python strings and has **no pictures today** (no `.pic`/`.png` in the guide). With data declared as `kicad_lib_manager/resources`, the icon loaded in the frozen exe. If guide pictures are added later they must be declared in the spec. [VERIFIED]
- Frozen layout facts: `sys._MEIPASS` is `<install>\_internal`; package `__file__` is `<install>\_internal\kicad_lib_manager\...`; `collection.APP_DIR` (`collection.py:28`, `Path(__file__).resolve().parent.parent`) therefore becomes `<install>\_internal`; `sys.executable` is the exe. [VERIFIED]
- Both the exe and the compiled installer have an `asInvoker` manifest, subsystem 2 (GUI), 7 icon resources (the PNG-compressed ICO entries are accepted by PyInstaller `icon=` and NSIS `MUI_ICON`). The frozen exe has no version resource unless the spec passes `version=` (tested: a `VSVersionInfo` file shows up as `CompanyName`, `FileVersion`, ... in the exe). [VERIFIED]
- Microsoft Defender command-line custom scan (`MpCmdRun -Scan -ScanType 3 -File <folder> -DisableRemediation`) of the 70 MB onedir folder and the 21.6 MB installer: "found no threats". SmartScreen reputation was not testable. [VERIFIED: scan output]
- HTTPS from the frozen app works: a read-only GET of the GitHub API from the frozen exe returned the real answer (HTTP 404 for `releases/latest` of this repository, `X-RateLimit-Limit` 60; bundled OpenSSL 3.0.19). TLS roots come from the Windows store. [VERIFIED]
- Quick test suite on a PySide6-Essentials-only venv, from a scratch clone, `KICAD_TEST_HIDE_KICAD=1`: 6400 passed, 4 skipped, 1 failed in 137 s. The failure is `tests/test_manifests.py::test_installed_versions_match_pins` (`version("PySide6")` has no distribution in an Essentials-only venv). [VERIFIED]

## Architecture Patterns

### System Architecture Diagram

```
 developer: one command                          GitHub: push tag v3.0.0
   scripts/build_installer.py                        .github/workflows/release.yml
        |                                                |
        |   (same script runs in both places)            |
        v                                                v
 [1 build venv] requirements-build.txt  ---------->  job "build" (windows-latest, contents: read)
        |                                              - pytest quick run (gate)
        v                                              - choco install nsis 3.13.0
 [2 _build_info.py]  hash of scan code (source tree),  - build_installer.py (steps 1-6)
     version, build stamp, MODULES                     - frozen --selftest x2
        |                                              - installer checks on the runner (install /S,
        v                                                  upgrade, downgrade refusal, running app,
 [3 PyInstaller] packaging/kicad_lib_manager.spec          Git hidden, uninstall keeps settings)
     entry: root script, datas: resources/notices         - upload-artifact (installer + .sha256)
        |  -> dist/KiCadLibraryManager/ (onedir)          |
        v                                                 v
 [4 frozen --selftest twice] offscreen, scratch      job "release" (ubuntu-latest, contents: write)
     scan -> reuse -> guide -> icon -> git -> exit 0     - download-artifact
        |                                                 - tag == _version check
        v                                                 - gh release create v3.0.0 <exe> <sha256>
 [5 makensis] packaging/installer.nsi (+detect.nsh)
        |  -> dist/KiCad-Library-Manager-3.0.0-setup.exe
        v
 [6 SHA-256 file] <exe>.sha256  ("<hex>  <name>", sha256sum format)

 Installed app, every start (source app identical):
   main() -> strip bundle entries from PATH (frozen) -> _pyversion.require()
          -> create Local\KiCadLibraryManager.Running mutex (installer's running-app check)
          -> startup.run -> MainWindow
                |-- scan (saved scan reused when scan-code signature matches; frozen signature from _build_info)
                |-- background: Git gate (catalog.ops.net_status) -> amber log line if missing/too old (D-04)
                |-- background: release_check.latest_release -> info log line + Help item (D-03)

 Installer run:
   .onInit -> DetectGit (PATH, HKCU, HKLM [64-bit view], Program Files) -> refuse downgrade (VersionCompare)
           -> running-app check (OpenMutexW) -> pages: licence, folder, Git page (only when missing), install
   Section -> RMDir /r $INSTDIR\_internal -> File /r dist -> uninstaller, shortcut, HKCU keys
   Uninstall -> remove own files + keys; ask (default No) about %APPDATA% and %LOCALAPPDATA% app folders
```

### Recommended Project Structure
```
packaging/
  kicad_lib_manager.spec     # committed PyInstaller spec (onedir, no UPX, Essentials)
  installer.nsi              # per-user NSIS script
  detect.nsh                 # DetectGit, IsAppRunning (shared with a test probe)
  version_info.py            # helper the spec uses to build the exe version resource from _version
scripts/
  build_installer.py         # the one local command (also used by CI)
  check_installer.py         # CI-only (winreg): install /S, upgrade, downgrade, running, git hidden, uninstall
requirements-build.txt       # pinned build venv
.github/workflows/release.yml
kicad_lib_manager/
  _version.py                # __version__ = "3.0.0" (hand edited)
  _build_info.py             # GENERATED, git-ignored: SCAN_CODE_HASH, VERSION, BUILD_STAMP, COMMIT, MODULES
  release_check.py           # Qt-free network lookup (new, top level, not in catalog/)
  running_marker.py          # Qt-free mutex (win32 only, silent on failure)
  selftest.py                # the --selftest mode
  resources/notices/         # THIRD-PARTY-NOTICES.txt, LGPL-3.0.txt, GPL-3.0.txt, python-LICENSE.txt (+ MIT LICENSE copied in by the spec)
```
`.gitignore` must gain: `build/`, `dist/`, `build-env/`, `kicad_lib_manager/_build_info.py`.

### Pattern 1: Version single source = `_version.py`, verified by a test
**What:** `kicad_lib_manager/_version.py` holds `__version__ = "3.0.0"`; the app, About, the release check, the build script, the installer (`/DAPPVERSION`) and the workflow's tag check read it. `pyproject.toml` keeps its static `version = "3.0.0"` (it has no build backend and no dist metadata exists at runtime, frozen or from source) and a test compares the two with `tomllib` (the repo already tests that pins match `requirements*.txt`).
**When to use:** always; do not make `pyproject.toml` dynamic and do not read it at runtime.
**Why not read `pyproject.toml` at build time into a generated file only:** source runs (the development path, tests, About) would have no version.
**Build stamp:** the build script writes `_build_info.py` just before freezing: `VERSION`, `SCAN_CODE_HASH`, `BUILD_STAMP` (UTC ISO seconds), `COMMIT` (`git rev-parse --short HEAD` or `"unknown"`), `MODULES`. Source runs fall back to `"source"` when the file is absent. About may show `Version 3.0.0` plus the commit and date in a muted line for a frozen build.
**Verified shape (spike):**
```python
# kicad_lib_manager/_build_info.py  (generated)
VERSION = "3.0.0"
SCAN_CODE_HASH = "<sha256 of the scan code, 64 hex chars>"
BUILD_STAMP = "2026-12-05T16:04:10Z"
MODULES = ("kicad_lib_manager", "kicad_lib_manager.app_icon", ...)  # 113 names in the spike
```

### Pattern 2: Frozen saved-scan signature from a build-time hash
**What:** `scan_cache._code_signature()` (`scan_cache.py:270-277`, `@functools.lru_cache`) hashes the `.py` files reachable from the scanner; frozen there are none, so it returns `""` and `load_fresh` refuses every saved scan (`not code or payload["code"] != code`). The build script computes the same hash from the source tree with `scan_cache._code_signature_of(<package dir>)` and writes it as `SCAN_CODE_HASH`; the frozen branch returns `sha256("frozen|" + SCAN_CODE_HASH)`.
**Why this and not "version + build stamp":** a stamp changes on every rebuild and every upgrade, forcing a full rescan after each update even when no scanner code changed; the build-time hash keeps exactly the source-mode semantic ("a widget or settings edit leaves the saved scan fresh"). It is stable across processes (verified: second process reused the scan).
**Import the generated module without `ast`-visible relative import:** `_scan_code_files` follows every `from . import x` inside the scan modules, so a normal `from ._build_info import ...` inside `scan_cache.py` would add the generated file to the source-mode hash. Use `importlib.import_module("kicad_lib_manager._build_info")` inside the frozen branch and declare `hiddenimports=["kicad_lib_manager._build_info"]` in the spec (verified working).
```python
# in scan_cache.py (needs `import sys`); returns "" when unreadable, as today
@functools.lru_cache(maxsize=None)
def _code_signature() -> str:
    if getattr(sys, "frozen", False):
        try:
            import importlib
            built = importlib.import_module("kicad_lib_manager._build_info").SCAN_CODE_HASH
        except (ImportError, AttributeError):
            return ""
        return hashlib.sha256(f"frozen|{built}".encode("utf-8")).hexdigest() if built else ""
    return _code_signature_of(Path(__file__).parent)
```
Guards: the build script asserts a non-empty hash; the selftest asserts `_code_signature()` non-empty and that the second start logs `Showing the saved scan`; a unit test sets `sys.frozen` and a fake `_build_info` module and checks non-empty and that it differs from the source hash. The same signature serves `save_addon_store` / `load_addon_store` (`scan_cache.py:642-720`), which also refuse an empty code.

### Pattern 3: Frozen environment hygiene (PATH, APP_DIR, stderr)
**PATH:** PyInstaller's PySide6 runtime hook puts `<install>\_internal\PySide6` and `<install>\_internal` at the front of PATH (spike: `meipass_on_path: true`); PyInstaller's own pitfalls page says the bootloader calls `SetDllDirectoryW`, that "calling this function also affects the children processes", and advises removing "any paths anchored in top-level application directory (`sys._MEIPASS`)" before launching external programs [CITED: pyinstaller.org/en/stable/common-issues-and-pitfalls.html]. `procs.run_process` and `start_process` pass no env, and `gitnet._env` / `gitops._env` copy `os.environ`, so git, kicad-cli and tasklist all inherit the bundle entries. **Verified fix:** at the very top of `main()` (before importing PySide6), when `sys.frozen`, drop every PATH entry equal to or under `sys._MEIPASS`. The whole selftest (window, guide, icon, git, 113 module imports) passed with the entries removed, and `meipass_on_path` was `False`.
```python
def strip_bundle_from_path() -> None:
    base = getattr(sys, "_MEIPASS", None)
    if not base:
        return
    root = os.path.normcase(os.path.abspath(base))
    kept = [p for p in os.environ.get("PATH", "").split(os.pathsep)
            if not p or not (os.path.normcase(os.path.abspath(p)) == root
                             or os.path.normcase(os.path.abspath(p)).startswith(root + os.sep))]
    os.environ["PATH"] = os.pathsep.join(kept)
```
**APP_DIR:** `collection.APP_DIR` frozen is `_internal`, so only that subfolder is protected from becoming a collection; use `Path(sys.executable).parent` when frozen.
**Console:** the exe is a windowed build (`console=False`): `sys.stdout`/`sys.stderr` are `None`. The package has no `print(` and no `logging` use, and `startup._say` already tests `sys.stderr is not None`. [VERIFIED: grep + read]

### Pattern 4: Running-app marker, a named mutex
**What:** the app creates `Local\KiCadLibraryManager.Running` with `CreateMutexW(None, False, name)` once at start (module-level handle, never closed; Windows removes it when the process ends, even on a crash, so there is no stale marker). The installer and uninstaller call `OpenMutexW(SYNCHRONIZE=0x00100000, ...)` through the NSIS System plugin.
**Verified:** a probe exe built from `detect.nsh` printed `running=1` while a PowerShell process held the mutex and again while the frozen exe's `--hold` mode held it, and `running=0` after both ended.
**Why not FindWindow:** Qt registers window classes named after the Qt version (the pattern is `Qt<version digits>QWindowIcon`, for example one name for 6.12.0 and another for 6.12.1) [ASSUMED: Qt source from memory, not checked this session], they are shared by every Qt app and the title starts with the library folder name, so no stable exact FindWindow key exists. A locked-file test of the exe is a possible second line of defence, not needed.
**Behaviour:** `.onInit`: if the mutex exists, `MB_RETRYCANCEL` "KiCad Library Manager is running. Close it, then choose Retry."; Cancel aborts. Silent mode (`/SD IDCANCEL`) aborts with a non-zero exit code; the exact code of `SetErrorLevel` + `Abort` in `.onInit` could not be run here: assert it in the CI installer check [ASSUMED].

### Pattern 5: NSIS installer (compiled and prototyped; behaviour not run on the owner's account)
Prototype compiled without warnings on NSIS 3.12 (`/DAPPVERSION=3.0.0 /DDISTDIR=<onedir> /DOUTDIR=<out>`), 21.6-29.7 MB output. Key content:
- Header: `Unicode true`, `ManifestDPIAware true`, `SetCompressor /SOLID lzma`, `RequestExecutionLevel user`, `InstallDir "$LOCALAPPDATA\Programs\KiCad Library Manager"`, `InstallDirRegKey HKCU "Software\KiCadLibraryManager" "InstallDir"` (an upgrade lands in the previous folder), `OutFile "...\KiCad-Library-Manager-${APPVERSION}-setup.exe"`, `VIProductVersion "${APPVERSION}.0"` plus `VIAddVersionKey`.
- Pages (MUI2): welcome, licence (MIT), directory, custom Git page (skipped with `Abort` when Git was found), instfiles, finish with `MUI_FINISHPAGE_RUN` ("Start KiCad Library Manager", checked) and the `SHOWREADME` slot repurposed as an unchecked "Create a desktop shortcut" checkbox calling `CreateShortCut "$DESKTOP\..."`. Silent installs skip the finish page, so no launch and no desktop shortcut there.
- `.onInit`: `SetRegView 64`, `DetectGit`, refuse downgrade (below), running-app loop.
- Section: `SetShellVarContext current`; `RMDir /r "$INSTDIR\_internal"` then `File /r "${DISTDIR}\*.*"` (PyInstaller folders are not additive, stale DLLs break imports; never `RMDir /r $INSTDIR`, a chosen folder may hold other things); `WriteUninstaller`; `CreateShortCut "$SMPROGRAMS\KiCad Library Manager.lnk"`; HKCU keys.
- Registry (all HKCU, no admin): app key `Software\KiCadLibraryManager` with `InstallDir`, `Version`, `GitAtInstall` (the found source, or `not found`: the hook CI reads to test the Git-missing path); uninstall key `Software\Microsoft\Windows\CurrentVersion\Uninstall\KiCadLibraryManager` with `DisplayName`, `DisplayVersion`, `Publisher`, `InstallLocation`, `DisplayIcon`, `UninstallString`, `QuietUninstallString`, `URLInfoAbout`, `NoModify=1`, `NoRepair=1`, `EstimatedSize` (from `${GetSize}`). The key names are new on purpose (D-02 only freezes the settings and AppUserModelID identifiers).
- Version compare and downgrade: `${VersionCompare} "<installed>" "<this>" $r` returns `1` when the installed version is newer, `2` when older, `0` when equal. Verified outputs: 3.0.0 vs 3.1.0 gives 2, 3.1.0 vs 3.0.0 gives 1, equal gives 0, 3.10.0 vs 3.9.0 gives 1 (numeric, not text), 3.0 vs 3.0.0 gives 0. A newer installed version aborts with a message (`/SD IDOK`, error level 4); equal and older install over it (equal = repair).
- Uninstaller: `RMDir /r "$INSTDIR\_internal"`, delete exe, `uninstall.exe`, shortcuts; `RMDir "$INSTDIR"` (non-recursive, so a user file inside keeps the folder); delete both HKCU keys; then `MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 ... /SD IDNO` before `RMDir /r "$APPDATA\KiCadExtLibManager"` (settings.ini, `scan_cache`, `addon_index`, `migration_draft`) and `RMDir /r "$LOCALAPPDATA\KiCadExtLibManager"` (backups). Default No; silent uninstall keeps everything; the text states the library collection is never removed. A collection is never touched because nothing in the script names a collection path.
- Silent uninstall gotcha for CI: the uninstaller copies itself to a temp folder and exits at once, so a plain `uninstall.exe /S` returns before the files are gone; run it as `uninstall.exe /S _?=<install dir>` (waits, leaves `uninstall.exe` and the folder) or poll [CITED: NSIS uninstaller docs, from memory: ASSUMED].

### Pattern 6: Git detection, installer and app agree
Installer order (prototype `DetectGit`): `SearchPath git.exe` (PATH), then `SetRegView 64` + `HKCU\Software\GitForWindows InstallPath`, then HKLM the same, each followed by `<InstallPath>\cmd\git.exe` existing, then `$PROGRAMFILES64\Git\cmd\git.exe`, then `$LOCALAPPDATA\Programs\Git\cmd\git.exe`.
**Verified on this machine with three compiled probe variants:** PATH on gives `PATH`; PATH skipped gives `HKLM` (`C:\Program Files\Git\cmd\git.exe`); PATH and registry skipped gives `ProgramFiles`. Without `SetRegView 64` the HKLM branch returns empty (the 32-bit installer is redirected to WOW6432Node), so the claim in D-08 is confirmed. The HKCU branch uses the same code but no HKCU key exists here, so it is untested.
**App side:** `gitops.find_git` (`gitops.py:79-83`) is PATH only: `Issue(Severity.WARNING, "git.not_found", "git was not found on PATH")`. Git for Windows offers "Use Git from Git Bash only", which leaves it off PATH; the installer would then report "found via HKLM" while the app and the D-04 line say "not found". Recommendation: add the same fallback to `find_git` after `shutil.which` fails and only when no `which` stand-in was injected: `winreg` HKCU then HKLM `Software\GitForWindows` `InstallPath` + `cmd\git.exe`, then `%ProgramFiles%\Git\cmd\git.exe`, `%LOCALAPPDATA%\Programs\Git\cmd\git.exe`; keep the "inside the repository" refusal. Tests that replace `shutil.which` with a stand-in returning None would now find the real Git on a dev machine, so add a conftest autouse stub of the new fallback function (the milestone STACK research recommended the same mirror).

### Pattern 7: App start Git warning (D-04)
Reuse `catalog.ops.net_status(root, *, which=None, version=None) -> NetStatus(net, version, refusal, warning)` (`ops.py:269-286`): it runs `find_git` then `git --version` and `gitnet.version_issues` (`MIN_NET_GIT = (2, 32)`, `MIN_NET_GIT_WARN = (2, 49, 1)`, gitnet.py:55,57). It starts a process, so run it in `run_in_background(work, on_result, on_failed, name=...)` (`widgets/background.py:147`) exactly like `_start_catalog_check` (main_window.py around 3980-4030): sequence number, ignore the answer when closing. On `refusal is not None` log one `"warning"` (amber in `log_panel.COLORS`) line with its own text (the existing `version_issues` texts end with "reopen the catalog", so write a new start text), for example: `Git was not found. The library catalog downloads and the Commit steps need Git for Windows. Download it from https://git-scm.com/download/win and restart this app.` and a too-old variant. No dialog; the old-version warning (below 2.49.1) is not part of D-04. **Verified in the frozen app:** `net_status(root)` returned version 2.56.1 and no refusal; `net_status(root, which=lambda name: None)` returned the refusal `Git was not found. The catalog needs Git to download libraries. Install Git for Windows, then reopen the catalog.`

**Testing the Git-missing page and the D-04 line without a machine lacking Git (D-05):**
1. Unit tests: `net_status(..., which=lambda n: None)` and a fake `version` for the too-old case; the main-window test replaces the background function and asserts one amber line and no dialog; a text test reads `installer.nsi` for the URL and wording (like `test_ci_workflow.py`).
2. The CI installer check on `windows-latest` hides Git on the ephemeral runner as the last step after checkout: `Rename-Item "C:\Program Files\Git" "Git.hidden"`, `reg delete "HKLM\SOFTWARE\GitForWindows" /f`, drop Git entries from PATH for the step, assert `where.exe git` fails; then run the installer `/S` and assert `HKCU\Software\KiCadLibraryManager\GitAtInstall` equals `not found`; then run the installed exe `--selftest --selftest-expect-no-git` (a flag that makes the selftest assert `net_status().refusal` is not None) instead of the normal git check. The image has Git 2.56.1 at `C:\Program Files\Git` [VERIFIED: runner-images readme]; that the key sits in HKLM and the runner user is an administrator is [ASSUMED] (same layout as here).
3. NSIS cannot show its pages headless; the page text is covered by the text test, and the decision (`GitAtInstall`) by step 2.

### Pattern 8: The release check (D-03)
New top-level module `kicad_lib_manager/release_check.py` (Qt-free, stdlib only), modelled on `catalog/githubapi.py` (generic User-Agent, no token, body cap, injected `opener(request, timeout) -> (status, body)`), kept out of `catalog/` because it is not a catalog thing; register it in `tests/test_layering.py` and add it to the modules the commit path must not reach (extend `NETWORK_MODULES` of `test_catalog_layering.py` or add a small AST test).
- Endpoint: `GET https://api.github.com/repos/sylvanoMTL/kicad-lib-manager/releases/latest`. GitHub's documentation: "The latest release is the most recent non-prerelease, non-draft release, sorted by the created_at attribute" [CITED: docs.github.com/en/rest/releases/releases#get-the-latest-release]. **Today the answer is 404** (the repository exists, is public, and has no release yet) [VERIFIED: live GET, `X-RateLimit-Limit: 60`]; treat 404 as "no release", silent. Unauthenticated limit: 60 requests per hour per IP [VERIFIED: response header]; one request per start is far below it; 403/429 are silent too.
- Defensive parse: status 200 only, body at most 256 KB, JSON object, `draft is False` and `prerelease is False`, `tag_name` must fullmatch `v?\d{1,4}\.\d{1,4}\.\d{1,4}` (a pre-release-looking tag is ignored). The release page URL is **built** from the validated tag (`https://github.com/sylvanoMTL/kicad-lib-manager/releases/tag/v3.1.0`), never taken from the response.
- Compare: tuples of ints (`(3, 10, 0) > (3, 9, 0)` is correct, text comparison is not); no `packaging` dependency. The running version `_version.__version__` that does not parse (for example a dev string) means no notice.
- Wiring: in `MainWindow.__init__` after `_start_scan`, `run_in_background(work, ...)` where `work` calls `release_check.latest_release()` and `newer_than(...)`; on a result log one `"info"` line `KiCad Library Manager {x.y.z} is available on GitHub.` and show a Help-menu action `Download Version {x.y.z}...` that calls `QDesktopServices.openUrl(QUrl(page))` (already imported in `main_window.py`). Create the action in `_build_menu` hidden (`setVisible(False)`) between User Guide and About, with a mnemonic that does not clash (the Help menu uses U and A today, `tests/test_menu_regroup.py` pins the menu structure and mnemonics: that test needs the new row and the hidden state). Cancel/ignore the answer when the window is closing (`self._closing`), like the catalog checks.
- Tests: an autouse fixture in `conftest.py` mirroring `_no_addon_list_network` replaces `release_check._default_opener` with one that raises `urllib.error.URLError`, so no MainWindow test reaches the network and the offline answer is silent; unit tests use fake openers (200 newer, 200 same, 200 older, 404, 403, malformed JSON, oversized body, prerelease true, a hostile tag such as `v3.1.0/../../x`, timeout, URLError).
**Verified prototype** (tested with fakes in the spike, see Code Examples).

### Pattern 9: `--selftest`
`kicad_lib_manager.py` stays the entry (tested as the PyInstaller entry next to the package folder of the same name: the build works and the frozen exe runs). `main()` gains: strip the bundle from PATH (frozen), `_pyversion.require()`, then `if "--selftest" in argv:` run `selftest.run(argv)` else `startup.run`. `selftest.run(workdir)` (offscreen Qt via `os.environ["QT_QPA_PLATFORM"] = "offscreen"` before the `QApplication`; everything under `workdir`):
1. build a tiny collection by hand (`Custom/Symbols/Atomic_Device.kicad_sym` with one symbol, `Custom/Footprints/Atomic_Footprints.pretty/R_0402.kicad_mod`, `Custom/3DModels`) so no git is needed;
2. `startup.apply_scratch_root(scratch)` and seed `settings.save_kicad_fp_dir(<empty folder>)`: **without a seeded footprint folder `_detect_kicad()` opens a blocking `QFileDialog` when KiCad is not installed (windows-latest has no KiCad)** (`main_window.py:1751-1791`);
3. `startup.start_window(["selftest", "--library-root", coll, "--scratch-root", scratch], {})`, show it, wait with a `QEventLoop` and a 50 ms timer until `not window._scan_running and window._worker is None` (90 s cap);
4. checks: icon loads (`app_icon.load_app_icon()`), `_code_signature()` non-empty, scan found `1 symbol libraries, 1 footprint libraries` in the log, saved scan file exists, on the second run the log has `Showing the saved scan`, `show_guide()` builds a `HelpDialog` whose `QTextBrowser` text is over 500 characters, `gitops.find_git` + `procs.run_process([git, "--version"])`, the mutex is created, every name in `_build_info.MODULES` imports (frozen only), `net_status` gate;
5. write `workdir/result.json` (a windowed exe has no console) and exit 0 only when every check passed. The driver runs it twice on the same folder (the first run legitimately reports `No saved scan yet`; the second must say it reused).
For "an import runs", the unit-level coverage stays in pytest (`tests/test_install_e2e.py` builds a synthetic package); the selftest proves the importer modules are inside the frozen build through the module-import check. A headless install of a synthetic loose package (`open_package` -> `detect_candidate` -> `build_plan` -> `apply_plan`, as in `test_install_e2e.py`) can be added to `selftest` if the planner wants a stronger frozen check; the fixtures that build the sample live in `tests/` and are not shippable, so the selftest would need its own tiny writer.
`selftest.py` can also run from source inside pytest (offscreen, scratch folders) so the logic is covered without a freeze.

### Pattern 10: Notices and About (PKG-07)
- **Finding:** the PySide6-Essentials and shiboken6 dist-info `licenses/` folders contain only `LicenseRef-Qt-Commercial.txt` (the commercial-terms stub), and their METADATA says `License: LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`. No LGPL or GPL text ships in the wheels. [VERIFIED: wheel contents read this session; no file in `PySide6/` or `shiboken6/` contains "GNU LESSER GENERAL PUBLIC LICENSE"]
- Ship, tracked in `kicad_lib_manager/resources/notices/` (the spec adds the repo `LICENSE` beside them as data): `THIRD-PARTY-NOTICES.txt`, `LGPL-3.0.txt` (fetched once from `https://www.gnu.org/licenses/lgpl-3.0.txt`, 7652 bytes, HTTP 200 [VERIFIED]) and `GPL-3.0.txt` (the LGPL text incorporates it; the plain `gpl-3.0.txt` fetch returned 0 bytes through the shell here, so fetch it the planner's way and check the size), Python's `LICENSE.txt` (exists in the Python 3.14 install folder [VERIFIED]; it covers CPython and its bundled third-party code, OpenSSL included in the frozen bundle).
- `THIRD-PARTY-NOTICES.txt` should state: Qt 6.12.0 and Qt for Python (PySide6, Shiboken6) 6.12.0 are used under the LGPL version 3 (the project also offers GPL-2.0/GPL-3.0 and commercial terms); the app does not modify Qt; Qt is linked dynamically and is shipped as separate DLL and `.pyd` files under the install folder's `_internal\PySide6`, so a user can replace them with their own build of the same version (the reason onedir, not onefile, is right); where the Qt and PySide6 6.12.0 source can be obtained: `https://download.qt.io/official_releases/qt/6.12/6.12.0/` and `https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.0-src/` (both HTTP 200 [VERIFIED]) and `https://code.qt.io/cgit/pyside/pyside-setup.git/` (HTTP 200 [VERIFIED]); the version of Qt found at runtime is `6.12.0` [VERIFIED: `qVersion()`]; the PyInstaller bootloader (GPL-2.0+ with the bootloader exception, runtime hooks Apache-2.0) [VERIFIED: its COPYING.txt]; CPython (PSF) with a pointer to the bundled Python licence file; Microsoft Visual C++ runtime DLLs (`VCRUNTIME140.dll`, `MSVCP140*.dll`) redistributed with Python and PySide6.
- The legal reading above (what an LGPL-3 binary redistribution needs) rests on forum and mailing-list opinion and the milestone research, not on an authoritative Qt page [ASSUMED]; it is not legal advice. Keep it simple and visible: notices in About, in the installer's licence area and in the installed `licenses\` folder.
- About (`_on_about`, `main_window.py:4378-4390`): title `About KiCad Library Manager`; `<h3>KiCad Library Manager {version}</h3>` from `_version`; the description lines; `Repository: github.com/sylvanoMTL/kicad-lib-manager` (today it links `github.com/sylvanoMTL/kicad_libraries`, the library collection); `Licence: MIT`; one line `Built with Qt 6.12.0 and Qt for Python (PySide6), used under the LGPL version 3.`; and a **Licences...** button that opens a small dialog (a `QTextBrowser`) listing the notice files. The two tests that call `_on_about` (`tests/test_main_window.py` around lines 2380 and 2411) must be revisited because the box gains a button.
- Resolve the files with one helper that tries `<package>/resources/notices/<name>` (works frozen and from source) and, for the MIT text, the repo root `LICENSE` in a source run.

### Pattern 11: Release workflow (`.github/workflows/release.yml`)
- Triggers: `push: tags: ["v*"]` and `workflow_dispatch` (a dry run that builds and tests everything without publishing; the `release` job has `if: startsWith(github.ref, 'refs/tags/v')`).
- Top level `permissions: contents: read`; only the `release` job has `contents: write`.
- Job `build` (`windows-latest`, `timeout-minutes: 30`): `git config --global core.autocrlf false`, `actions/checkout@v7`, `actions/setup-python@v7` (`python-version: "3.14"`), `python -m pip install -r requirements-dev.txt`, `python -m pytest` (the gate), `choco install nsis --version=3.13.0 -y --no-progress` (the Windows Server 2025 image that `windows-latest` points to has no NSIS: zero hits in its readme [VERIFIED], and Chocolatey 2.7.5 is installed [VERIFIED]), `python scripts/build_installer.py` (it finds `makensis.exe` under `%ProgramFiles(x86)%\NSIS`, overridable with `MAKENSIS`), frozen selftest x2 (inside the script), `python scripts/check_installer.py` (installer checks), `actions/upload-artifact@v7`.
- Job `release` (`ubuntu-latest`, `needs: build`, `contents: write`): `actions/download-artifact@v8`, check `GITHUB_REF_NAME == "v" + version` (the version printed by the build job from `_version`, passed through an output or an artifact file), then
  `gh release create "$GITHUB_REF_NAME" KiCad-Library-Manager-<v>-setup.exe KiCad-Library-Manager-<v>-setup.exe.sha256 --title "KiCad Library Manager <v>" --notes-file release-notes.md --verify-tag` with `GH_TOKEN: ${{ github.token }}`. The notes file carries the SHA-256 value, the SmartScreen paragraph and the install steps.
- SHA-256 file: the build script writes `<installer>.sha256` as `<64 hex lowercase>  <file name>\n` (two spaces, `sha256sum -c` compatible); one implementation (`hashlib`) for the local command and CI.
- Checkout depth: the build job does not need history (the history scan stays in `ci.yml`).
- Pins: tags by major (`@v7`, `@v8`), consistent with the existing test; the existing test forbids `secrets.` in `ci.yml` only, a new `test_release_workflow.py` should assert: triggers, one `contents: write` and only in the release job, no `pull_request_target`, every `uses:` an `actions/` tag pin, the NSIS version pinned, tag check present, `--verify-tag` present.
- Local `gh` is 2.88.1 here; `gh release create` is only run in CI. Nothing in this research created tags, releases or issues.

### Pattern 12: The local one-command build (`scripts/build_installer.py`)
Run with the project interpreter: `.\env\Scripts\python.exe scripts\build_installer.py` (stdlib only). Steps, each failing the script with a clear message:
1. Read `_version.__version__` (import by path, no PySide6 needed), refuse a dirty or mismatched `pyproject.toml` version.
2. Create `build-env` with `sys.executable -m venv` if missing; install `requirements-build.txt` when its hash differs from the stamp stored inside `build-env`.
3. Write `kicad_lib_manager/_build_info.py` (hash from `scan_cache._code_signature_of`, imported inside the build venv).
4. `build-env\Scripts\python.exe -m PyInstaller --noconfirm --clean --distpath dist --workpath build\pyinstaller packaging\kicad_lib_manager.spec` with `PYTHONDONTWRITEBYTECODE=1`.
5. Frozen selftest twice on a temp work folder (the first run legitimately has no saved scan; the second must reuse it).
6. `makensis /DAPPVERSION=<v> /DDISTDIR=<abs dist folder> /DOUTDIR=<abs dist> packaging\installer.nsi` run with the cwd at `packaging\` (relative files in the .nsi resolve from there; pass absolute paths for the rest).
7. Write the `.sha256` file; print the two paths and the size.
Options worth having: `--no-installer` (freeze and selftest only), `--clean` (delete `build/`, `dist/`).

### Anti-Patterns to Avoid
- **Onefile, UPX, or a full-PySide6 build venv.** D-06; they add start time, antivirus noise and 20 MB.
- **`RMDir /r $INSTDIR` in the installer or uninstaller.** A user can pick any folder; remove only `$INSTDIR\_internal` and named files, then `RMDir` (non-recursive).
- **`SetRegView 32` (the NSIS default) for the Git lookup.** Misses the 64-bit key (verified).
- **Taking the release URL or notes from the GitHub answer.** Build the URL from a regex-validated tag.
- **Importing `_build_info` with a normal relative import inside `scan_cache.py`.** It joins the source-mode signature walk.
- **Starting the selftest without seeding KiCad's footprint folder.** A modal `QFileDialog` hangs the run on a machine without KiCad.
- **Writing into the install folder.** Everything the app writes is in `%APPDATA%`, `%LOCALAPPDATA%` or the collection (unchanged).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Running-app detection in NSIS | Window-class matching, process-list parsing | Named mutex + System plugin `OpenMutexW` | Verified; no stale marker after a crash |
| Version comparison in the installer | String compare | `${VersionCompare}` from `WordFunc.nsh` | Numeric per part (verified 3.10.0 > 3.9.0) |
| Version comparison in the app | A `packaging` dependency, regex-less splits | `tuple(int)` after a strict `fullmatch` | No new runtime dependency |
| SHA-256 sidecar | A PowerShell one-liner in YAML | One `hashlib` function in the build script | Same bytes locally and in CI |
| Exe version resource | Hand-edited `rc` files | A `VSVersionInfo` file generated from `_version` and passed as `version=` to `EXE` | Verified in the spike |
| Release publication | A third-party action | `gh release create` | Preinstalled, fewer supply-chain links |
| HTTPS to GitHub | A bundled `certifi` | stdlib `urllib` (TLS roots from the Windows store, verified frozen) | Nothing to bundle or update |
| Windows child console suppression | New `subprocess` calls | `procs.run_process` / `start_process` (D-09); no other `subprocess.run/Popen/call/check_output`, `os.system` or `os.startfile` exists in the package (grep) | Already enforced; keep new code (release check, mutex) free of child processes |
| Git lookup | A second copy of the order | One `find_git` with the registry fallback, mirrored by `detect.nsh` | Installer and app must not disagree |

**Key insight:** every part of this phase is configuration plus three small, tested code seams (frozen signature, PATH hygiene, mutex). Anything bespoke (a custom updater, window matching, hand-written zip/hash code) adds risk without removing any requirement.

## Runtime State Inventory

Not a rename phase for state, but D-01 renames displayed names and D-02 forbids touching identifiers; the uninstaller and any "remove settings" logic depend on where state really lives.

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | Settings `%APPDATA%\KiCadExtLibManager\settings.ini` (QSettings IniFormat, org `KiCadExtLibManager`, app `settings`, printed by `fileName()` this session) with `scan_cache\`, `addon_index\`, `migration_draft\` beside it; backups `%LOCALAPPDATA%\KiCadExtLibManager\backups` (`fsutil.py:258-278`: `return base / "KiCadExtLibManager" / "backups"` with `base` from `LOCALAPPDATA`). The milestone STACK note that backups sit under APPDATA is wrong. | Code edit only for displayed names; no data migration. Uninstaller question names both folders. |
| Live service config | None. | none |
| OS-registered state | New: HKCU uninstall key, HKCU app key, Start menu shortcut (and optional desktop shortcut). The AppUserModelID `KiCadExtLibManager.App` (`app_icon.py:9`) is set at runtime and stays. | The installer registers them; the uninstaller removes them. |
| Secrets/env vars | None; release workflow uses the built-in `github.token` only. | none |
| Build artifacts | `build/`, `dist/`, `build-env/`, generated `_build_info.py`: new, must be git-ignored. A stale `_build_info.py` is inert in source runs. | `.gitignore` entries. |

## Common Pitfalls

### Pitfall 1: The dead saved scan in the installed app
**What goes wrong:** every start logs `The saved scan was made by a different version of this app` because `_code_signature()` is `""` without `.py` files.
**Why:** `load_fresh` requires `code` non-empty and equal.
**How to avoid:** Pattern 2; selftest second-run check; unit test with `sys.frozen`.
**Warning signs:** the log line above on the second start of the installed app.

### Pitfall 2: Bundle folders on PATH reach every child process
**What goes wrong:** git, kicad-cli and tasklist start with `<install>\_internal\PySide6` and `<install>\_internal` first on PATH (and the bootloader's DLL directory), so a child that falls back to PATH can load the bundle's DLLs.
**How to avoid:** strip them at the top of `main()` (verified); add a unit test that a frozen start leaves no `sys._MEIPASS` entry in `os.environ["PATH"]`.
**Warning signs:** `git.exe` or `kicad-cli.exe` "entry point not found" dialogs only in the installed app.

### Pitfall 3: A modal dialog during an unattended run
**What goes wrong:** `_detect_kicad()` opens `QFileDialog.getExistingDirectory` when KiCad's footprints are not found and no folder is saved (CI runners, a clean account without KiCad). An offscreen selftest then waits forever.
**How to avoid:** seed `kicad_fp_dir` in the scratch settings (Pattern 9) and keep the 90 s cap. Note for the owner's hand test: with KiCad installed machine-wide the installed app finds it; with none it asks, which is existing behaviour.

### Pitfall 4: Smart App Control blocks unsigned installers outright
**What goes wrong:** on a Windows 11 machine with Smart App Control on, an unsigned installer is blocked and there is **no "Run anyway"**: "There is currently no way to bypass Smart App Control protection for individual apps" [CITED: support.microsoft.com, Smart App Control article]. The ordinary SmartScreen "Windows protected your PC" box (More info, then Run anyway) is a reputation warning, not proof of a problem [CITED: search results, vendor and press guides; MEDIUM].
**How to avoid / document (D-07):** README and release notes: unsigned app; for SmartScreen choose More info then Run anyway; verify the SHA-256 (`Get-FileHash .\KiCad-Library-Manager-<v>-setup.exe -Algorithm SHA256` compared with the `.sha256` file) before running; if Smart App Control is on, the only options are to turn it off in Windows Security (it can be turned back on after recent Windows updates, per Microsoft) or to run from source; a signed build is FUT-02. **For the owner's D-05 test account:** Smart App Control is a machine-wide setting, so it applies in a new local account too; check it before the test.

### Pitfall 5: Upgrade over a running or stale install
**What goes wrong:** copying over a running exe fails; leftover `_internal` files from an older build cause import errors.
**How to avoid:** mutex check first; `RMDir /r "$INSTDIR\_internal"` before `File /r`; downgrade refusal; `InstallDirRegKey` keeps the folder.

### Pitfall 6: `RMDir /r` on a user-chosen folder
**What goes wrong:** the directory page lets the user pick any folder (Documents); a recursive remove of `$INSTDIR` deletes their files.
**How to avoid:** remove only `_internal`, the exe, `uninstall.exe`, the licence copies; then non-recursive `RMDir`. Test: install into a folder holding a marker file, uninstall, marker survives.

### Pitfall 7: Silent uninstall returns immediately
**What goes wrong:** a CI check reads the folder right after `uninstall.exe /S` and sees it still there.
**How to avoid:** `uninstall.exe /S _?=<dir>` or wait/poll; then remove `uninstall.exe` by hand in the test.

### Pitfall 8: Title change misses a place
**What goes wrong:** one of the pinned places keeps the old name; or a CRLF file is rewritten wholesale.
**How to avoid:** the list below; Edit tool for CRLF files; run the three test modules that pin titles.

**Places that pin the old name `KiCad External Lib Manager`** (grep of the repository this session, excluding `env/` and `.planning/`):

| Place | Value (verbatim) |
|-------|------------------|
| `kicad_lib_manager/main_window.py:79` | `APP_TITLE = "KiCad External Lib Manager"`; used at 886-887 (`How to use the {APP_TITLE}`), 894-895 (`About {APP_TITLE}`), 1250 (`setWindowTitle(f"{_folder_name(self._root)} - {APP_TITLE}")`), 4381 and 4384 (About title and `<h3>{APP_TITLE} v1.0</h3>`) |
| `kicad_lib_manager/startup.py:19, 140` | imports `APP_TITLE`; fatal start box title (follows the constant) |
| `kicad_lib_manager/widgets/catalog_dialog.py:55` | `CATALOG_TITLE = "Library Catalog - KiCad External Lib Manager"` |
| `kicad_lib_manager/widgets/help_dialog.py:81` | `"<p><b>KiCad External Lib Manager</b> automates the process:</p>"` |
| `kicad_lib_manager/widgets/help_dialog.py:1226` | `self.setWindowTitle("User Guide — KiCad External Lib Manager")` |
| `tests/test_catalog_dialog.py:124` | `assert cd.CATALOG_TITLE == "Library Catalog - KiCad External Lib Manager"` |
| `tests/test_main_window_root.py:115` | `assert window.windowTitle() == "My Parts - KiCad External Lib Manager"` |
| `tests/test_main_window_root.py:257` | `assert window.windowTitle() == "b - KiCad External Lib Manager"` |
| `CLAUDE.md:57` | `The window title is \`<folder name> - KiCad External Lib Manager\`.` |
| `.claude/CLAUDE.md:103` | names the constant `APP_TITLE` only (the name stays; no text change needed) |
Already correct: `kicad_lib_manager/_pyversion.py` (`TITLE = "KiCad Library Manager"`), `kicad_lib_manager.py` docstring, `README.md` title. Unchanged on purpose (D-02): `APP_ORG = "KiCadExtLibManager"` and `APP_NAME = "settings"` (`settings.py:19-20`), `APP_USER_MODEL_ID = "KiCadExtLibManager.App"` (`app_icon.py:9`), `fsutil.py:278`, and the tests that pin them (`test_app_icon.py`, `test_fsutil.py`, `test_isolation.py`, `conftest.py`, `customfixtures.py`). Docs tests pin phrases: check `tests/test_help_dialog.py` and `tests/test_docs_split.py` after editing the guide text.

### Pitfall 9: The frozen exe has no console and no stderr
Unhandled exceptions in a windowed PyInstaller exe show PyInstaller's own message box; nothing is logged. `_say`/`_fatal` already cope with `sys.stderr is None`. Optional: a `sys.excepthook` that writes a crash note beside the settings; not required by PKG-04.

### Pitfall 10: PySide6 6.12.1 is already on PyPI
Pins must stay identical in `requirements.txt`, `pyproject.toml` and `requirements-build.txt` (add a test that compares them, like the existing manifest tests); do not let the build venv float.

## Code Examples

### Spec (verified form; paths adjusted for `packaging/`)
```python
# packaging/kicad_lib_manager.spec   (PyInstaller 6.22.3, tested as a scratch spec)
import os
here = os.path.dirname(os.path.abspath(SPEC))
root = os.path.dirname(here)
res = os.path.join(root, "kicad_lib_manager", "resources")

a = Analysis(
    [os.path.join(root, "kicad_lib_manager.py")],            # the real entry; the name clash with the package folder is harmless (tested)
    pathex=[root],
    datas=[(res, "kicad_lib_manager/resources"),              # icon + notices (the notices folder is inside resources)
           (os.path.join(root, "LICENSE"), "kicad_lib_manager/resources/notices")],
    hiddenimports=["kicad_lib_manager._build_info"],           # imported through importlib in scan_cache
    excludes=["tkinter"],
    noarchive=False,
)
# Trim (spike: 104 MB -> 70 MB, installer 29.7 -> 21.6 MB): software OpenGL and Qt translations are unused
a.binaries = [b for b in a.binaries if not b[0].lower().endswith("opengl32sw.dll")]
a.datas = [d for d in a.datas if "translations" not in d[0].replace("\\", "/").split("/")]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="KiCadLibraryManager",
          console=False, upx=False,
          version=os.path.join(root, "build", "version_info.txt"),   # generated by the build script from _version
          icon=os.path.join(res, "app_icon.ico"))
COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="KiCadLibraryManager")
```
The trim is a recommendation, not a requirement (see Open Questions); `qdirect2d.dll`, `qminimal.dll` and the TLS and image plugins stay as the PyInstaller hook collected them.

### Build info writer (tested in the spike)
```python
import datetime, pathlib, sys
pkg = pathlib.Path(sys.argv[1])                      # <repo>/kicad_lib_manager
sys.path.insert(0, str(pkg.parent))
from kicad_lib_manager import scan_cache
h = scan_cache._code_signature_of(pkg)
assert h, "the scan code could not be hashed"
modules = []
for p in sorted(pkg.rglob("*.py")):
    parts = list(p.relative_to(pkg.parent).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    modules.append(".".join(parts))
(pkg / "_build_info.py").write_text(
    '"""Written by scripts/build_installer.py; not in git."""\n'
    f'VERSION = "{version}"\nSCAN_CODE_HASH = "{h}"\n'
    f'BUILD_STAMP = "{datetime.datetime.now(datetime.timezone.utc):%Y-%m-%dT%H:%M:%SZ}"\n'
    f"MODULES = {tuple(modules)!r}\n", encoding="utf-8")
```

### NSIS detection functions (compiled and run as a probe; this is the shared include)
```nsis
; packaging/detect.nsh
!include "LogicLib.nsh"
!include "WordFunc.nsh"
!insertmacro VersionCompare
!define MUTEX_NAME "Local\KiCadLibraryManager.Running"

; Output: $R0 = full path of git.exe or "", $R1 = PATH | HKCU | HKLM | ProgramFiles | LocalAppData
Function DetectGit
  Push $0
  StrCpy $R0 ""
  StrCpy $R1 ""
  SearchPath $0 "git.exe"
  ${If} $0 != ""
    StrCpy $R0 $0
    StrCpy $R1 "PATH"
    Goto detect_done
  ${EndIf}
  SetRegView 64
  ReadRegStr $0 HKCU "Software\GitForWindows" "InstallPath"
  ${If} $0 != ""
  ${AndIf} ${FileExists} "$0\cmd\git.exe"
    StrCpy $R0 "$0\cmd\git.exe"
    StrCpy $R1 "HKCU"
    Goto detect_done
  ${EndIf}
  ReadRegStr $0 HKLM "Software\GitForWindows" "InstallPath"
  ${If} $0 != ""
  ${AndIf} ${FileExists} "$0\cmd\git.exe"
    StrCpy $R0 "$0\cmd\git.exe"
    StrCpy $R1 "HKLM"
    Goto detect_done
  ${EndIf}
  ${If} ${FileExists} "$PROGRAMFILES64\Git\cmd\git.exe"
    StrCpy $R0 "$PROGRAMFILES64\Git\cmd\git.exe"
    StrCpy $R1 "ProgramFiles"
    Goto detect_done
  ${EndIf}
  ${If} ${FileExists} "$LOCALAPPDATA\Programs\Git\cmd\git.exe"
    StrCpy $R0 "$LOCALAPPDATA\Programs\Git\cmd\git.exe"
    StrCpy $R1 "LocalAppData"
  ${EndIf}
  detect_done:
  Pop $0
FunctionEnd

; Output: $R2 = 1 when the app's mutex exists, else 0
Function IsAppRunning
  Push $0
  StrCpy $R2 0
  System::Call 'kernel32::OpenMutexW(i 0x00100000, i 0, w "${MUTEX_NAME}") p .r0'
  ${If} $0 <> 0
    StrCpy $R2 1
    System::Call 'kernel32::CloseHandle(p r0)'
  ${EndIf}
  Pop $0
FunctionEnd
```
Compile switches for test probes: the prototype wrapped each branch in `!ifndef SKIP_PATH` / `SKIP_REGISTRY`; the planner can keep a probe `.nsi` in the repo for a CI check of the detection, or rely on the installer-level `GitAtInstall` check.

### App-side mutex (Qt-free; tested in the frozen exe)
```python
# kicad_lib_manager/running_marker.py
import sys
_NAME = "Local\\KiCadLibraryManager.Running"
_handle = None

def create(platform: str | None = None) -> bool:
    """Create the named mutex the installer looks for; True when created. Never raises; a non-Windows start does nothing."""
    global _handle
    if (sys.platform if platform is None else platform) != "win32":
        return False
    try:
        import ctypes
        _handle = ctypes.windll.kernel32.CreateMutexW(None, False, _NAME)
        return bool(_handle)
    except Exception:
        return False
```
Note the doubled backslash (a single `\K` in a normal string literal works today but raises a `SyntaxWarning` in 3.14, seen in the spike). Call it from `startup.run` next to `set_app_user_model_id()`; the handle stays referenced for the life of the process; do not use it to block a second instance (not requested).

### Release check (tested with fakes in the spike; 11 assertions passed)
```python
# kicad_lib_manager/release_check.py  (stdlib only)
OWNER, REPO = "sylvanoMTL", "kicad-lib-manager"
API_URL = f"https://api.github.com/repos/{OWNER}/{REPO}/releases/latest"
MAX_BYTES, TIMEOUT = 256 * 1024, 10.0
_TAG_RE = re.compile(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})")

@dataclass(frozen=True)
class Release:
    version: tuple[int, int, int]
    tag: str
    @property
    def text(self): return ".".join(str(p) for p in self.version)
    @property
    def page(self): return f"https://github.com/{OWNER}/{REPO}/releases/tag/{self.tag}"   # built, never taken from the answer

def parse_version(text):
    if not isinstance(text, str): return None
    m = _TAG_RE.fullmatch(text.strip())
    return None if m is None else (int(m[1]), int(m[2]), int(m[3]))

def latest_release(*, opener=None, timeout=TIMEOUT):
    request = urllib.request.Request(API_URL, headers={"Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "kicad-lib-manager"}, method="GET")
    try:
        status, body = (opener or _default_opener)(request, timeout)
    except (OSError, ValueError, socket.timeout):          # URLError and timeouts are OSErrors
        return None
    if status != 200 or len(body) > MAX_BYTES: return None   # 404 no release, 403/429 rate limit: silent
    try: data = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError): return None
    if not isinstance(data, dict) or data.get("draft") is not False or data.get("prerelease") is not False: return None
    version = parse_version(data.get("tag_name"))
    return None if version is None else Release(version, data["tag_name"].strip())

def newer_than(current, release):
    have = parse_version(current)
    return release if have is not None and release is not None and release.version > have else None
```
`_default_opener` returns `(response.status, response.read(MAX_BYTES + 1))` and turns `HTTPError` into `(e.code, b"")` (the same shape as `catalog/githubapi.py`; reuse its same-host redirect handler idea if the planner wants redirects restricted to `https://api.github.com/`).

### Release job (skeleton)
```yaml
name: release
on:
  push:
    tags: ["v*"]
  workflow_dispatch:
permissions:
  contents: read
jobs:
  build:
    runs-on: windows-latest
    timeout-minutes: 30
    steps:
      - run: git config --global core.autocrlf false
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with: { python-version: "3.14" }
      - run: python -m pip install -r requirements-dev.txt
      - run: python -m pytest
      - run: choco install nsis --version=3.13.0 -y --no-progress
      - run: python scripts/build_installer.py
      - run: python scripts/check_installer.py
      - uses: actions/upload-artifact@v7
        with: { name: installer, path: dist/KiCad-Library-Manager-*-setup.exe* }
  release:
    if: startsWith(github.ref, 'refs/tags/v')
    needs: build
    runs-on: ubuntu-latest
    permissions:
      contents: write
    steps:
      - uses: actions/download-artifact@v8
        with: { name: installer }
      - env:
          GH_TOKEN: ${{ github.token }}
        run: |
          # check the tag equals the version in the file names, then publish
          gh release create "$GITHUB_REF_NAME" KiCad-Library-Manager-*-setup.exe KiCad-Library-Manager-*-setup.exe.sha256 --verify-tag --title "KiCad Library Manager ${GITHUB_REF_NAME#v}" --notes-file release-notes.md
```
(The release job needs the repository's `release-notes.md` template: check out with `actions/checkout@v7` there too, or generate the notes in the build job and upload them.)

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| PyInstaller without Python 3.14 support | 6.15.0 added 3.14; 6.22.3 is current and measured | 2025-08 (6.15.0), 2026-09 (6.22.3) | PyInstaller is viable; Nuitka not needed |
| `PySide6` meta-package in the freeze venv | `PySide6-Essentials` | n/a | 20 MB smaller, tests pass |
| `windows-latest` assumed to carry installer tooling | Image (Windows Server 2025) has Inno Setup 6.7.1 and WiX 3.14.1 but no NSIS | image 20261129 | `choco install nsis --version=3.13.0` |
| Unsigned installers run after "Run anyway" | Smart App Control (Windows 11) blocks unsigned apps with no per-app override | current Windows 11 | README must say so; signing is FUT-02 |

**Deprecated/outdated:** the milestone STACK note that backups are in `%APPDATA%` (they are in `%LOCALAPPDATA%`); the milestone suggestion of `hatchling`/`pyproject` dynamic version (no build backend is needed; `_version.py` plus a test is enough).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Dropping `opengl32sw.dll` is safe for a widgets-only app on every real machine (selftest ran offscreen only) | Spike, Spec | Blank or failed window on an odd GPU or VM; revert is one spec line; the D-05 hand test on a real GPU is the check |
| A2 | Dropping Qt translations changes nothing (the app installs no `QTranslator`) | Spec | Qt's own dialog buttons stay English on non-English Windows (they already are without a translator) |
| A3 | The Qt window class name pattern `Qt<version>QWindowIcon` is version-bearing (so FindWindow is a poor key) | Pattern 4 | Low; the mutex works regardless |
| A4 | Exit code of `SetErrorLevel` + `Abort` in `.onInit` under `/S` (4 downgrade, 5 running) | Pattern 4, 5 | CI check would just record the real codes; adjust the test |
| A5 | A plain `uninstall.exe /S` returns before removal and `_?=` makes it wait | Pattern 5, Pitfall 7 | CI check adapts |
| A6 | The runner user is an administrator and Git's key is in HKLM, so the CI "hide Git" steps work | Pattern 7 | The Git-missing CI check needs another hiding method (e.g. PATH plus registry in a copy) |
| A7 | `choco install nsis --version=3.13.0` installs to `%ProgramFiles(x86)%\NSIS\makensis.exe` on the runner | Pattern 11 | The build script's lookup falls back to `PATH`/`MAKENSIS`; adjust the step |
| A8 | Legal reading of what an LGPL-3 redistribution of Qt needs (licence text, notice, source pointer, replaceable dynamic libraries) | Pattern 10 | The owner may want a stricter notice; not legal advice |
| A9 | `Smart App Control` default state on a new Windows 11 install | Pitfall 4 | Microsoft's page says "in most cases ... will automatically turn on" only; the owner checks their own setting |
| A10 | OpenSSL in the bundle is Apache-2.0 (3.x line) | Pattern 10 | The notice wording; the Python `LICENSE.txt` carries the bundled-code licences |
| A11 | The PyInstaller PySide6 hook, not the bootloader, puts the two bundle folders on PATH (observed, cause not isolated) | Pattern 3 | None for the fix, which acts on the observed PATH |

## Open Questions (RESOLVED)

**Resolutions (orchestrator, 2026-12-05):**
- Q1 RESOLVED: trim both in 3.0.0 (the app paints with QtWidgets raster only); the D-05 hand test on the owner's real machine is the check, and the revert stays one spec line.
- Q2 RESOLVED: yes, extend `gitops.find_git` with the same registry and folder fallback as the installer (HKCU/HKLM `GitForWindows` InstallPath, then Program Files), stubbed in `conftest.py` so no test reads the real registry.
- Q3 RESOLVED: Smart App Control is Off on the owner's PC (`HKLM\SYSTEM\CurrentControlSet\Control\CI\Policy` `VerifiedAndReputablePolicyState` = 0, read 2026-12-05), so the D-05 test installer is not blocked; the README still documents Smart App Control for other users.
- Q4 RESOLVED (planner's choice within this rule): the selftest does the module-import check, the scan and saved-scan reuse; a headless synthetic import is added only if a minimal writer exists without new test-only code paths in the app.
- Q5 RESOLVED: the planner drafts the README and release-notes text from Pitfall 4 in plain language; the owner reads it at the release checkpoint.

1. **Trim `opengl32sw.dll` and translations (104 MB to 70 MB, 29.7 to 21.6 MB installer)?**
   - Known: the trimmed build passes the selftest; the app uses QtWidgets only.
   - Unclear: behaviour on real GPUs and VMs.
   - Recommendation: trim both in the first release, check on the owner's real machine in the D-05 test, and keep the revert as a single spec line. If the owner prefers zero risk, keep both DLLs for 3.0.0.
2. **Extend `gitops.find_git` with the registry and folder fallback?**
   - Known: D-04 says reuse `find_git`; the installer's check (D-08) looks beyond PATH.
   - Unclear: whether the owner accepts the behaviour change for all callers.
   - Recommendation: yes (small, consistent, previously recommended by the milestone research); stub it in `conftest.py` for tests.
3. **Smart App Control on the owner's PC** may make the unsigned installer impossible to test (no "Run anyway"). Ask the owner to check Windows Security > App & browser control before the D-05 test; if it is on, the choices are to turn it off for the test or to bring signing (FUT-02) forward.
4. **Frozen "an import runs" depth:** module-import check only, or also a headless install of a synthetic loose package in `--selftest`? Recommendation: add the headless install if the planner finds a minimal writer (the importer needs a symbol, a footprint and a model file); otherwise the module check plus the existing pytest e2e is enough.
5. **Release notes and README text for SmartScreen / Smart App Control** need owner-visible wording; the planner drafts them from Pitfall 4.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.14 (python.org) | build venv, tests | yes | 3.14.4 locally (`py -3.14` and the project env); runner has 3.14.10 cached | none needed |
| NSIS `makensis` | installer build | yes locally | 3.12 (`<NSIS>\makensis.exe`) | CI: `choco install nsis --version=3.13.0` |
| Git for Windows | Git detection checks, selftest git step | yes | 2.56.1 (`C:\Program Files\Git`, HKLM `GitForWindows`) | n/a |
| Microsoft Defender CLI (`MpCmdRun.exe`) | optional local scan | yes | n/a | none needed |
| PowerShell 5/7 | CI installer checks, mutex probes | yes | n/a | Python `ctypes` |
| `gh` CLI | release creation (CI only) | yes locally 2.88.1; runner 2.106.0 | n/a | none needed |
| PyPI access | build venv install | yes | n/a | n/a |
| Windows `windows-latest` | CI | n/a here | Windows Server 2025, image 20261129, Chocolatey 2.7.5, Git 2.56.1, Inno Setup 6.7.1, WiX 3.14.1, no NSIS | choco |
| KiCad | selftest (not wanted), importer tests | not required | selftest seeds a fake footprint folder; CI runs with `KICAD_TEST_HIDE_KICAD=1` as today | n/a |

**Missing dependencies with no fallback:** none.
**Missing dependencies with fallback:** NSIS on `windows-latest` (install with Chocolatey).

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.1.1 with pytest-qt 4.5.0, pytest-xdist 3.8.0, pytest-timeout 2.4.0 (pins in `pyproject.toml` and `requirements-dev.txt`) |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` (`-n 8 --dist worksteal -m 'not slow'`, strict markers, 300 s timeout) |
| Quick run command | `.\env\Scripts\python.exe -m pytest` (about 90 s per the project note; measured 137 s on a loaded machine in the Essentials venv) |
| Full suite command | `.\env\Scripts\python.exe -m pytest --full` |

### Phase Requirements to Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PKG-01 | `_version.py` equals `pyproject.toml`; spec, nsi and requirements-build text checks (no UPX, onedir, `RequestExecutionLevel user`, pins equal the dev pins) | unit (text) | `pytest tests/test_packaging_files.py -x` | Wave 0 |
| PKG-01 | Build script steps (with fake runners): writes `_build_info.py` with non-empty hash, SHA-256 file format, makensis lookup | unit | `pytest tests/test_build_installer.py -x` | Wave 0 |
| PKG-01 | Real build on the owner's machine / CI | integration (slow, not in the quick run) | `python scripts/build_installer.py` | Wave 0 (script) |
| PKG-02 | Installer: install /S, shortcut, keys, downgrade refused, running app refused, upgrade over old, uninstall keeps settings and a marker file | CI-only integration | `python scripts/check_installer.py` (windows) | Wave 0 |
| PKG-03 | Git page text and URL in `installer.nsi`; `GitAtInstall` with Git hidden (CI); `find_git` fallback with fake registry and folders; D-04 start line (amber, one line, no dialog) with `which=lambda n: None` | unit + CI | `pytest tests/test_gitops.py tests/test_main_window_git_notice.py -x` | Wave 0 |
| PKG-04 | Frozen `_code_signature` non-empty (fake `sys.frozen` and `_build_info`); PATH stripping; `--selftest` in source mode twice reuses the scan; frozen selftest twice in CI | unit + slow + CI | `pytest tests/test_selftest.py -x`; CI runs the frozen exe | Wave 0 |
| PKG-04 | No console flash: guard that no `subprocess.` call exists outside `procs.py` (add if missing), `run_process` flag test already exists | unit | `pytest tests/test_procs.py -x` | exists (extend) |
| PKG-05 | `release.yml` text test (triggers, permissions split, pins, tag check, `--verify-tag`) | unit (text) | `pytest tests/test_release_workflow.py -x` | Wave 0 |
| PKG-06 | `release_check` parse/compare/openers; MainWindow shows the log line and the Help item only for a newer version, silent otherwise, never a dialog, thread off the GUI | unit | `pytest tests/test_release_check.py tests/test_main_window_release.py -x` | Wave 0 |
| PKG-07 | Notice files exist and are non-empty (LGPL text over 7000 bytes), About shows version, repository, MIT, Qt line and the Licences button; spec ships the notices | unit | `pytest tests/test_notices.py tests/test_main_window.py -x` | Wave 0 (+ edit existing About tests) |
| D-01 | No source or doc still says `KiCad External Lib Manager` (grep test over the package and `CLAUDE.md`) and the three pinned tests use the new title | unit | `pytest tests/test_catalog_dialog.py tests/test_main_window_root.py tests/test_docs_split.py -x` | exists (edit) |

### Sampling Rate
- **Per task commit:** the touched test modules.
- **Per wave merge:** `.\env\Scripts\python.exe -m pytest` (the quick run).
- **Phase gate:** quick run green, then `scripts/build_installer.py` once locally, the `release.yml` dry run (`workflow_dispatch`) green, then the owner's clean-account hand test (D-05).

### Wave 0 Gaps
- [ ] `tests/test_packaging_files.py`, `tests/test_build_installer.py`, `tests/test_release_workflow.py`, `tests/test_release_check.py`, `tests/test_main_window_release.py`, `tests/test_notices.py`, `tests/test_selftest.py`
- [ ] `conftest.py` autouse fixtures: no network for `release_check`, stub for the `find_git` fallback
- [ ] `tests/test_layering.py` / `tests/test_catalog_layering.py` entries for the new modules; `tests/test_menu_regroup.py` row for the hidden Help item
- [ ] `scripts/check_installer.py` and the CI wiring (cannot run in the quick suite)

## Security Domain

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | The release check uses no token or credential; the workflow uses the built-in `github.token` only in the release job |
| V3 Session Management | no | n/a |
| V4 Access Control | yes | Per-user install, `RequestExecutionLevel user`, writes only to HKCU and the user's folders; workflow `permissions: contents: read` with a write grant only on the publishing job |
| V5 Input Validation | yes | Strict `fullmatch` of the GitHub tag, 256 KB body cap, type checks; URL built from the validated tag, never from the response |
| V6 Cryptography | yes | TLS through the OS trust store with default certificate verification (urllib); SHA-256 published for the installer (`hashlib`, no custom crypto) |
| V10/V14 Build and supply chain | yes | Exact pins for the build venv, major-tag action pins limited to `actions/*`, no third-party release action, NSIS version pinned in CI, no `pull_request_target`, no secrets beyond `github.token` |

### Known Threat Patterns for this stack
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Hostile or malformed release JSON (tag with path segments, huge body) | Tampering | Regex `fullmatch`, size cap, constructed URL, silent failure |
| DLL search-path hijack through bundle folders on PATH of child processes | Elevation | Strip `sys._MEIPASS` entries at start |
| Recursive delete of a user-chosen install folder | Tampering / Denial | Remove only named files and `_internal`; non-recursive `RMDir` |
| Tampered installer download | Tampering | Published SHA-256 (README tells the user how to check it), release built only in CI from a tag |
| Build venv dependency substitution | Tampering | Exact pins, one human check on first install (legitimacy seam flagged SUS for lack of statistics) |
| Release by an unreviewed workflow change | Elevation | `contents: write` only in the release job; text test locks permissions and `uses:` pins; tag must equal `_version` |
| Installer launched while the app runs (corrupt update) | Denial | Mutex check, refuse or ask to retry |
| Unsigned binary tampering after download | Spoofing | Not mitigated by signature (FUT-02); SHA-256 and documented SmartScreen / Smart App Control behaviour |

## Sources

### Primary (HIGH confidence)
- Spike measurements in `<temp>/kicad-libmgr-21-spike/` (PyInstaller 6.22.3 builds, frozen selftest, NSIS 3.12 compile and probes, Defender scan, scratch-clone test run, GitHub API GET from the frozen exe).
- PyPI JSON for pyinstaller, pyinstaller-hooks-contrib, pyside6-essentials, shiboken6, altgraph, pefile, pywin32-ctypes; pypistats.org recent downloads.
- Chocolatey community API (`nsis` 3.13.0, published 2026-09-27).
- `actions/runner-images` Windows Server 2025 readme (image 20261129.346.1: no NSIS, Inno Setup 6.7.1, WiX 3.14.1, Git 2.56.1, Chocolatey 2.7.5, GitHub CLI 2.106.0); GitHub API latest releases of the four actions.
- PyInstaller 6.22.3 `COPYING.txt` (bootloader exception); wheel dist-info of PySide6-Essentials and shiboken6 6.12.0.
- Repository files read this session: `pyproject.toml`, `requirements*.txt`, `ci.yml`, `kicad_lib_manager.py`, `startup.py`, `scan_cache.py`, `procs.py`, `gitops.py` (find_git), `catalog/gitnet.py`, `catalog/ops.py` (`net_status`), `catalog/githubapi.py`, `app_icon.py`, `settings.py`, `fsutil.py` (default_backup_dir), `collection.py` (APP_DIR), `widgets/background.py`, `main_window.py` (check wiring, About, Help menu, `_detect_kicad`), `tests/conftest.py` (network fixtures), `tests/test_layering.py`, `tests/test_catalog_layering.py`, `tests/test_ci_workflow.py`, `tests/test_menu_regroup.py`.

### Secondary (MEDIUM confidence)
- docs.github.com REST "Get the latest release" (non-draft, non-prerelease, sorted by `created_at`).
- pyinstaller.org common-issues-and-pitfalls and runtime-information pages (SetDllDirectory affects children; remove `sys._MEIPASS` PATH entries; `_MEIPASS` is `_internal` in onedir).
- support.microsoft.com "What is Smart App Control" (no per-app bypass; can be re-enabled after recent updates).

### Tertiary (LOW confidence)
- Forum and mailing-list threads on LGPL obligations for bundled PySide6 (community opinion only; no Qt page found).
- Press and vendor guides on the SmartScreen "More info, Run anyway" flow.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - built and ran it; versions read from PyPI and pip.
- Architecture: HIGH for freeze, signature, PATH, mutex, Git detection, release check; MEDIUM for the installer's upgrade/uninstall/silent behaviour (compiled, not run) and the CI hide-Git steps.
- Pitfalls: HIGH for those measured here; MEDIUM for Smart App Control on the owner's machine and LGPL wording.

**Research date:** 2026-12-05
**Valid until:** 2026-12-19 for the version pins and runner image facts (PySide6 6.12.1 just appeared; the runner image changes weekly); the design findings stay valid until the freeze tool, Qt or the runner image major version changes.

---

## Addendum 2026-12-05: Nuitka (D-06 changed)

**Researched:** 2026-12-05, after the owner changed D-06 from PyInstaller onedir to **Nuitka standalone** (during plan 21-08, before the first real build).
**Scope:** only what the switch changes. Every earlier section stays as written; where this addendum conflicts with it, **this addendum wins** (list of superseded items at the end of this section).
**Confidence:** HIGH for everything built and run in the spike below (six Nuitka builds, the frozen selftest, makensis `/WX`, Defender, a same-machine PyInstaller baseline). MEDIUM for the installer's upgrade and uninstall behaviour (compiled and listed with 7-Zip, never run) and for the CI build time (estimated from a 4-job build here). The licence reading is not legal advice.

### Summary

Nuitka 4.4.1 standalone builds the app on this machine with the local Visual Studio Build Tools 2022 (MSVC 14.3), PySide6-Essentials 6.12.0 and the **unmodified entry script**. The frozen exe passes the app's own selftest twice (second run reuses the saved scan) once three PyInstaller assumptions are replaced: `sys.frozen` does not exist (Nuitka sets the module global `__compiled__` instead), `sys.executable` is a **fake** `python.exe` that does not exist in the output folder, and there is no `_internal` folder (the DLLs and `.pyd` files sit beside the exe). Four findings change the plans more than the options themselves:

1. **Nuitka downloads Dependency Walker at the first standalone build on Windows** (`https://dependencywalker.com/depends22_x64.zip`, no hash check, with an HTTP fallback in its downloader). With stdin closed it stops with `FATAL: Nuitka does not work in '--mode=standalone' or '--mode=onefile' on Windows without dependency walker.` Pre-placing the zip in Nuitka's cache after checking its SHA-256 removes the prompt, the unpinned download and the need for `--assume-yes-for-downloads`.
2. **The build environment shrinks from nine to four pins**: PySide6-Essentials, shiboken6, Nuitka and setuptools. Nuitka has no required dependency, is published as a source archive only, and builds with `--no-build-isolation` and setuptools alone (verified in a fresh venv, then the whole app compiled in that venv). That sdist build runs Nuitka's `setuptools` backend at install time, which the owner's package checkpoint (21-08 Task 2) must say.
3. **`strip_bundle_from_path` is not needed** and `collection._app_dir` needs no frozen branch: the compiled modules' `__file__` is `<install>\kicad_lib_manager\<module>.py`, so the existing `Path(__file__).resolve().parent.parent` already is the install folder. The only PATH change comes from PySide6's own `__init__` (it also does it in a source run) and points at a folder that holds `.pyd` files and plugin folders but no DLL.
4. **The installer cannot use `RMDir /r $INSTDIR\_internal` any more.** The uninstaller removes exactly the files of the build from a generated include (one `Delete` per file, one non-recursive `RMDir` per folder, deepest first), and an upgrade or repair lets the installed version's own uninstaller remove its files first. Prototyped: the installer compiles with `makensis /WX` on NSIS 3.12 (24.2 MB).

Size, speed and scan result are a wash against PyInstaller on the same machine (installer 24.2 MB against 24.7 MB, selftest run about 1.2 s for both, Defender found no threats in either). The cost is the build: about 5 to 6 minutes cold here (PyInstaller: under 2 minutes including the pip install), a C compiler requirement, and one non-PyPI download.

**Primary recommendation:** keep the plan structure, swap the freeze step. Add `packaging/nuitka-options.txt` (one option per line, read by `scripts/build_installer.py`), pin `Nuitka==4.4.1` and `setuptools==84.2.1` beside the two Qt pins, pre-place the hash-checked Dependency Walker zip in a project-local `NUITKA_CACHE_DIR` under `build/`, run Nuitka with stdin closed and `--msvc=14.3`, move `build/nuitka/KiCadLibraryManager.dist` to `dist/KiCadLibraryManager` so every later step keeps its path, generate the uninstall list next to the build info, and detect the compiled app with `"__compiled__" in globals()`.

### What replaces what

| PyInstaller piece (as built in 21-02, 21-03, 21-06, 21-07) | Nuitka replacement | Evidence |
|---|---|---|
| `packaging/kicad_lib_manager.spec` | `packaging/nuitka-options.txt` | Q3; options file built and used in builds 3 to 6 |
| `requirements-build.txt` with nine pins | four pins (Q1) | fresh venv built and compiled the app |
| `pip install --no-deps -r requirements-build.txt` | two passes: setuptools first, then the rest with `--no-build-isolation` | Nuitka is an sdist |
| `build/version_info.txt` (VSVersionInfo) | `--company-name`, `--product-name`, `--file-description`, `--file-version`, `--product-version`, `--copyright` | exe properties read back |
| `sys.frozen` in `scan_cache._code_signature` and in `selftest` | `"__compiled__" in globals()` | probe in the compiled exe |
| `collection._app_dir(frozen, executable)` with `sys.executable` | plain `Path(__file__).resolve().parent.parent` (no frozen branch) | probe plus selftest `folder` check |
| `procs.strip_bundle_from_path` using `sys._MEIPASS`, called first in `main()` | removed; selftest `folder` check replaces the invariant | PATH identical to the launching PATH before PySide6 loads |
| `dist/KiCadLibraryManager/_internal/...` | flat folder: exe, DLLs, `.pyd` files, `PySide6/`, `shiboken6/`, `kicad_lib_manager/resources/...` | listing below |
| installer `RMDir /r "$INSTDIR\_internal"` (install and uninstall) | old uninstaller via `ExecWait`; generated `Delete`/`RMDir` list | compiled `/WX` |
| PyInstaller notice in THIRD-PARTY-NOTICES, `_internal\PySide6` wording | Nuitka notice, new Qt file locations | Q2 |
| Q1 trim (`opengl32sw.dll`, translations) in the spec | nothing to trim: Nuitka's PySide6 plugin does not ship them | listing below |

### Spike results (measured this session)

Scratch folder `<temp>/kicad-libmgr-21-nuitka/`, a copy of `main` exported with `git archive HEAD` (commit `2e9790c`), throwaway venvs from `py -3.14` (Python 3.14.4, python.org build), offscreen Qt, scratch folders only. Nothing was written to `<repo>` except this addendum. Nuitka `--version` reported: `Version C compiler: cl (cl 14.3).`, `Flavor: CPython Official`, `Commercial: None`.

| Build | Condition | Time | Notes |
|---|---|---|---|
| 1 | cold cache, 16 jobs | 291 s | `Compiled 132 C files using clcache with 0 cache hits and 132 cache misses` |
| 2 | warm cache, a few files changed, 16 jobs | 221 s | 130 of 133 hits |
| 3 | cold cache, `--jobs=4` (the runner's core count) | 352 s | 0 of 134 hits; the closest local figure to CI |
| 4 | warm cache, code changed, `--jobs=4` | 242 s | 132 of 134 hits |
| 5, 6 | warm, other options or another venv | 236 s, 239 s | 134 of 134 hits |

The cache saves only 1 to 2 minutes: the Python-level phase (report: 516 modules, 68 s optimisation, 12 s code generation) and the link do not use it. The local C cache is 260 MB. PyInstaller on the same machine, run through the repo's own `scripts/build_installer.py --no-installer` (venv, pip, freeze, both selftests): 112 s.

**Output (build 4, default plugin set):** folder `KiCadLibraryManager.dist` (named by `--output-folder-name`), 66 files in 12 folders, 85.9 MiB (`du` says 87 MB), zip 34.0 MiB; the exe is 23 MiB. Layout:
```
KiCadLibraryManager.exe        python314.dll  python3.dll  vcruntime140*.dll  msvcp140*.dll
qt6core.dll qt6gui.dll qt6widgets.dll qt6network.dll qt6svg.dll  (lower-case names, beside the exe)
libcrypto-3.dll libssl-3.dll libffi-8.dll  _ssl.pyd _hashlib.pyd _socket.pyd _ctypes.pyd _lzma.pyd ... (stdlib extension modules)
PySide6/  QtCore.pyd QtGui.pyd QtWidgets.pyd QtNetwork.pyd  qt-plugins/{iconengines,imageformats,platforms,styles,tls}/
shiboken6/ Shiboken.pyd  msvcp140*.dll         shiboken6.abi3.dll pyside6.abi3.dll (beside the exe)
kicad_lib_manager/resources/app_icon.ico, app_icon.png, notices/{LICENSE, THIRD-PARTY-NOTICES.txt, LGPL-3.0.txt, GPL-3.0.txt, PYTHON-LICENSE.txt}
```
There is no `.py` file and no `_internal`; every module of the app is inside the exe, and the folder holds only the data files named with `--include-data-*` (`resources/` incl. the `notices/` folder and the repo `LICENSE`). Data files land where the code already looks: `app_icon.icon_path()` resolved to `<install>\kicad_lib_manager\resources\app_icon.ico` and the file exists (probe). The 7 icon sizes (`Adding 7 icon(s) from icon file`) sit in one icon group; version resource read back: `FileVersion=3.0.0.0`, `ProductName=KiCad Library Manager`, `CompanyName`, `FileDescription`, `LegalCopyright=MIT licence; see Help > About > Licences`, `OriginalFilename=KiCadLibraryManager.exe`; subsystem 2 (GUI); the manifest holds `asInvoker` once and no admin level. Nuitka picks no `opengl32sw.dll` and no Qt translations (the `--noinclude-qt-translations` option only concerns QtWebEngine), so the Q1 trim is the default. `QtNetwork` rides along because PySide6's own `__init__.py` imports it (report: `PySide6 ... line 89 ... import fromlist`); excluding it is not worth the risk.

**Frozen selftest** (`QT_QPA_PLATFORM=offscreen`, scratch folders, `--selftest --selftest-dir D --selftest-report R`, then again with `--selftest-expect-reuse`): before the code changes the first failure was `selftest failed: signature: the scan signature is empty, so a saved scan can never be reused` (start and scan had already passed); after them both runs print `selftest passed: 10 checks` (the old nine plus the new `folder` check), exit 0. Run time: two series of 7 runs each, same machine, same selftest, offscreen: Nuitka 1.10 to 1.32 s, PyInstaller 1.15 to 1.28 s (one outlier of 1.59 s); the very first run of a freshly built Nuitka exe took 3.2 s (new files, real-time anti-virus scan), the second run on the same folder 1.2 s. The same selftest passes with the lean plugin set (below) and in the four-package venv. The PyInstaller baseline printed `selftest passed: 9 checks` (it has no `folder` check).

**What Nuitka put into the process** (probe in the compiled exe):
- `"__compiled__" in globals()` is `True` in every compiled module of the package (6 of 6 probed) and in `__main__`; `__compiled__` is a `__nuitka_version__` tuple with `containing_dir`, `python_runtime_dir`, `process_exe`, `standalone=True`, `onefile=False` [VERIFIED: probe; documented in the user manual: "Nuitka does *not* `sys.frozen` unlike other tools ... we have the module attribute `__compiled__`", README.rst of the 4.4.1 source archive, section Detecting Nuitka at run time].
- `sys.frozen` and `sys._MEIPASS` are absent. `sys.executable` is `<install>\python.exe`, **a file that does not exist**; `sys.argv[0]` is the full path of the exe; `sys.path` holds only the install folder (twice).
- Environment: no variable added; `GetDllDirectoryW` empty. `PATH` before PySide6 is imported equals the launching PATH, and a child process sees the same. Importing PySide6 prepends `<install>\PySide6` (as it prepends `site-packages\PySide6` in a source run: verified by importing it in a plain venv). That folder holds `QtCore.pyd` and friends and `qt-plugins\`, no DLL; the Qt DLLs are in the install root, which is never on PATH. The selftest `folder` check passed with this PATH.

**Defender:** `MpCmdRun -Scan -ScanType 3 -File <folder> -DisableRemediation` on the Nuitka output folder and on the compiled installer: both `found no threats`. SmartScreen and VirusTotal reputation were not testable (unsigned, never uploaded).

**Installer:** `makensis /V2 /WX` (NSIS 3.12) on a stand-in copy of the repo's `installer.nsi` with the changes of Q5 and the real Nuitka folder: exit 0, no warning, 50 s, `KiCad-Library-Manager-3.0.0-setup.exe` 24,236,177 bytes. 7-Zip lists 66 app files in it. The same repo installer around the PyInstaller output of the same commit: 24,729,058 bytes (38 s); that PyInstaller folder is 77.1 MiB in 114 files, zip 33.6 MiB. The installer was never started.

**Everything the spike downloaded** (nothing system-wide): from PyPI into the scratch venvs `pyside6-essentials==6.12.0`, `shiboken6==6.12.0`, `setuptools==84.2.1`, `wheel==0.48.0`, `packaging==26.4`, `Nuitka==4.4.1` (source archive 4,948,510 bytes, sha256 `217fe3dcf4c9a7a946286c48a3e539517674298af8d42975b47576b3adedbf17`); for the PyInstaller baseline the nine packages of `requirements-build.txt`; from `dependencywalker.com` one file by hand (below). **Nuitka itself downloaded nothing** in any build: builds ran with stdin closed (a prompt is answered `no (default non-interactive)`), without `--assume-yes-for-downloads`, with `--update-check=never`. Nuitka's cache lived in a scratch `NUITKA_CACHE_DIR`; the user-level pip cache now also holds the built Nuitka wheel.

### Q1: pins, legitimacy, and how the build script installs and checks them

`requirements-build.txt` (replaces the nine PyInstaller pins):
```
PySide6-Essentials==6.12.0
shiboken6==6.12.0
Nuitka==4.4.1
setuptools==84.2.1
```
`wheel` and `packaging` are **not needed**: a fresh venv with only these four installed (`pip install --no-deps --no-build-isolation --no-cache-dir nuitka==4.4.1` after setuptools took 53 s and `pip check` said `No broken requirements found.`), and the whole app then compiled in it (default options) with the same 66-file list as the larger venv and a passing selftest, twice [VERIFIED: build 6; `pyinstaller`, `pyinstaller-hooks-contrib`, `altgraph`, `pefile`, `pywin32-ctypes` and `packaging` leave the file]. Nuitka's `requires_dist` lists only extras (`zstandard` for onefile, `imageio` for icon conversion, `toml`/`wheel`/`setuptools` for building wheels), none used here [VERIFIED: PyPI JSON of 4.4.1]. Version choice: 4.4.1 (2026-12-01) is what was tested here; 4.4 (2026-11-26) and 4.3.5 (2026-11-08, the milestone's measured version) exist. The seam calls 4.4.1 `too-new`; the pin is exact, so the planner may pick 4.3.5 only after re-running builds 3 and the selftest with it (not done).

| Package | Registry | First upload | Downloads last week (pypistats) | Source repo | Seam verdict | Disposition |
|---|---|---|---|---|---|---|
| Nuitka 4.4.1 | PyPI, **source archive only** | 2013-02-25 | 194,342 (854,634 last month) | github.com/Nuitka/Nuitka | SUS (`too-new`, `unknown-downloads`) | Flagged: one `checkpoint:human-verify` (the existing 21-08 Task 2, now four packages plus the download below) |
| setuptools 84.2.1 | PyPI | long established | 258,741,711 | github.com/pypa/setuptools | not rerun (already pinned) | Pin only |
| PySide6-Essentials 6.12.0, shiboken6 6.12.0 | PyPI | unchanged from the main research | | | unchanged | unchanged |
| Dependency Walker 2.2 x64 (`depends22_x64.zip`) | not PyPI: `dependencywalker.com` | zip entries dated 2006-10-29, server `Last-Modified` 2024-06-25 | n/a | none (closed source) | n/a | Approved **only with the pinned hash** (below) |

Removed from the pins: pyinstaller, pyinstaller-hooks-contrib, altgraph, pefile, pywin32-ctypes, packaging. `wheel` was installed in the first spike venv and then shown to be unnecessary; do not add it. **Packages removed due to SLOP verdict:** none. **Flagged SUS:** Nuitka (above). The seam's SUS comes from missing statistics and a four-day-old release, not from a finding; the cross-checks above are the evidence. Nuitka's `setup.py` has no network, subprocess or `exec` call (grep), but **installing a source archive runs its build backend**; the checkpoint text must say so. Optional hardening, not tested: hash-pin the four lines (`pip install --require-hashes`); the Nuitka archive hash is above.

**How the build script installs and checks them** (changes to `ensure_build_env`, `scripts/build_installer.py`):
1. Create `build-env` as today (`sys.executable -m venv`; a python.org CPython 3.14, never the MSYS2 Python: Nuitka reports the flavor and the exe bundles that interpreter's `python314.dll`).
2. When the stamp (sha256 of the pins file) differs: pass 1 `pip install --disable-pip-version-check --no-deps setuptools==<pin>` (the pin read from the file); pass 2 `pip install --disable-pip-version-check --no-deps --no-build-isolation -r requirements-build.txt`. Without `--no-build-isolation` pip builds the sdist in a temporary environment with **unpinned** `setuptools>=42` and `wheel` from PyPI, which breaks the exact-pin model. (`pip install --build-constraint` is the alternative; it was not tried.) Then `pip check`, then the existing always-run `pip list --format=json` comparison with the pins (the name normaliser already maps `Nuitka` and `PySide6_Essentials`).
3. `check_dev_pin` is unchanged (it looks for `pyside6-essentials` and `shiboken6`).
4. The existing `default_runner` passes no stdin; add `stdin=subprocess.DEVNULL` so Nuitka can never prompt, interactive terminal or not (with a terminal the prompt default is Yes, in CI it is No).
5. Time: the sdist build adds about 1 minute to the first install.

### Q2: Nuitka's licence

- **Facts.** The compiler is under the GNU AGPL version 3 (PyPI classifier `License :: OSI Approved :: GNU Affero General Public License v3 or later (AGPLv3+)`; `LICENSE.txt`, `NOTICE.txt` in the archive) [VERIFIED: PyPI JSON and the 4.4.1 source archive]. The archive's `LICENSE-RUNTIME.txt` is the "Nuitka Runtime Library Exception, Version 1.0", an additional permission under section 7 of the AGPL. It applies to files "that bear a notice placed by the copyright holder ... stating that the file is governed by AGPLv3 along with this Exception"; the runtime sources carry it (245 files under `nuitka/build` name it, for example `HelpersStrings.c`: `See also: "Nuitka Runtime Library Exception, Version 1.0" in file "LICENSE-RUNTIME.txt"`). The two headers without it are third-party: `hedley.h` is CC0-1.0 and `incbin.h` is public domain by their own headers [VERIFIED: read in the archive].
- **Verbatim grant** (section 1): "You have permission to propagate a work of Target Code formed by combining the Runtime Library with Independent Modules, even if such propagation would otherwise violate the terms of AGPLv3, provided that all Independent Modules are combined with the Runtime Library through the Compilation Process. You may then convey such a combination under terms of your choice." "Independent Module" means a module "not derived from or based on the Runtime Library"; using its interface "for the purpose of valid compilation/linking does not make a module 'derived from'". Section 2 says the exception does not cover the compiler or a modified compiler.
- **What it means here** [ASSUMED: my reading, not legal advice]: the app's own code is an Independent Module and the exe is Target Code, so the MIT licence of the app stays as it is and the installer needs **no AGPL text and no source offer for Nuitka**. The AGPL applies to Nuitka itself, which is not shipped (it is only the build tool in `build-env`). The sentence in STACK.md ("wording not verified from the official LICENSE") is now verified from the archive text.
- **What to ship.** Nothing is required by the exception text. Recommended courtesy and accuracy, replacing section 3 of `THIRD-PARTY-NOTICES.txt`: "3. Nuitka: the app is compiled with Nuitka. The small runtime library Nuitka links into the program is under the GNU Affero General Public License version 3 with the Nuitka Runtime Library Exception version 1.0, which lets the compiled program use any licence. The Nuitka compiler itself is not part of the app. https://nuitka.net/ and https://github.com/Nuitka/Nuitka". Section 2's bullet must change from "the `_internal\PySide6` folder" to the real layout: the Qt DLLs (`qt6core.dll`, `qt6gui.dll`, `qt6widgets.dll`, `qt6network.dll`, `qt6svg.dll`) sit beside the exe and the PySide6 `.pyd` files in its `PySide6` folder, as separate files a user can replace with their own build of the same version (still true: no Qt code is linked into the exe, which holds only the compiled app and stdlib modules). The CPython licence entry stays (Nuitka bundles `python314.dll` and the stdlib), and so does the VC runtime entry (the runtime DLLs are in the root and in `shiboken6\`).
- `tests/test_notices.py::test_third_party_notice_names_qt_and_the_source` pins the needles `"PyInstaller"` and `"_internal"` (verbatim in the file); they become `"Nuitka"`, `"Nuitka Runtime Library Exception"` and, for the Qt bullet, a file name such as `qt6core.dll`.

### Q3: the build command line, the options file, the Qt plugin set

**Where the options live:** a committed file `packaging/nuitka-options.txt`, one option per line, `#` comment lines, read by `scripts/build_installer.py` and passed as separate argv items (no shell, so values with spaces need no quoting; verified with `--product-name=KiCad Library Manager`). Reasons: (a) `kicad_lib_manager.py` stays byte for byte as it is, so the Phase 20 old-Python guard and `tests/test_python_minimum.py`'s pin of the imports in `main()` are untouched (the unmodified entry compiled and ran in build 1); `# nuitka-project:` comment lines would also need a second place for the values the script computes; (b) like the spec before it, the file is plain text that `tests/test_packaging_files.py` can check (mode, no onefile, windowed, plugin, icon, data); (c) the script adds only what depends on `_version`. `[tool.nuitka]` in `pyproject.toml` with `--project` was rejected: `pyproject.toml` is CRLF, pinned by manifest tests, and the `--project` semantics were not tried.

The file as built and run (builds 3 to 6, with `--msvc=latest`, which resolved to 14.3; `--msvc=14.3` was verified accepted in a small standalone build and `--msvc=14.2`, not installed, fails with `FATAL: Failed unexpectedly in Scons C backend compilation` and no download):
```
# Nuitka options of KiCad Library Manager, one per line (read by scripts/build_installer.py).
# Paths are relative to the repository root, the folder the build script runs Nuitka in.
--mode=standalone
--enable-plugin=pyside6
--windows-console-mode=disable
--windows-icon-from-ico=kicad_lib_manager/resources/app_icon.ico
--include-package=kicad_lib_manager
--include-data-dir=kicad_lib_manager/resources=kicad_lib_manager/resources
--include-data-files=LICENSE=kicad_lib_manager/resources/notices/LICENSE
--output-dir=build/nuitka
--output-folder-name=KiCadLibraryManager
--output-filename=KiCadLibraryManager.exe
--msvc=14.3
--company-name=sylvanoMTL
--product-name=KiCad Library Manager
--file-description=KiCad Library Manager
--copyright=MIT licence; see Help > About > Licences
--update-check=never
--report=build/nuitka-report.xml
```
The script appends `--file-version=<v>.0` and `--product-version=<v>.0` (Nuitka takes up to four numbers; `3.0.0` becomes `3.0.0.0`) and runs, in the repository root, `build-env\Scripts\python.exe -m nuitka <options> kicad_lib_manager.py` with `PYTHONDONTWRITEBYTECODE=1`, `NUITKA_CACHE_DIR=<repo>/build/nuitka-cache` and stdin closed. Notes on each choice:

- `--mode=standalone` is the folder build; `--mode=onefile` stays forbidden (D-06, LGPL). The old name `--standalone` is not used (Nuitka 4 documents `--mode=`).
- `--include-package=kicad_lib_manager` pulls in every module of the package, including the generated `_build_info` that `scan_cache` and `selftest` import only through `importlib.import_module("kicad_lib_manager._build_info")` and the modules the selftest imports by name from `_build_info.MODULES`. The selftest `modules` check passes inside the compiled exe [VERIFIED]. Without it the constant-string `import_module` is probably still followed, but the package-wide flag is the guarantee.
- `--windows-console-mode=disable` gives a GUI-subsystem exe with no console window. Handles inherited from a parent still work: the selftest result line reached the redirected stderr here, and `--selftest-report` is the dependable channel. An unhandled exception in a windowed Nuitka exe is silent; `--force-stderr-spec=...` exists to debug that (README, "Windows Programs without console give no errors"), not recommended for the release.
- **Qt plugins:** the plugin's default set is `iconengines,imageformats,platforms,styles,tls` (log line `Including Qt plugins 'iconengines,imageformats,platforms,styles,tls' below 'PySide6\qt-plugins'`), 66 files, 85.9 MiB. **Recommendation: keep the default** and add no `--include-qt-plugins`, `--noinclude-qt-plugins` or `--noinclude-qt-translations`. Measured alternative (build 5, `--noinclude-qt-plugins=tls,iconengines,imageformats`): 51 files, 82.3 MiB, zip 32.5 MiB, selftest passes; it drops the 10 image-format plugins, the SVG icon engine, three TLS backends and `qt6svg.dll`, about 4 MB, for no benefit the owner asked for. The app decodes its own `.ico` and uses Python's `ssl` for HTTPS, but nothing in the selftest draws a JPEG or SVG, so the hand test (D-05) is the only check of such a trim. The offscreen plugin must stay (the selftest needs `qoffscreen`).
- **Unused Qt modules:** nothing to exclude. Only `QtCore`, `QtGui`, `QtWidgets` and `QtNetwork` (pulled in by PySide6's own `__init__`) are compiled in; there is no QtQuick, QtPdf or QtVirtualKeyboard in the output, which is why the folder is smaller than the untrimmed PyInstaller one without a trim list.
- `--output-folder-name` gives `build/nuitka/KiCadLibraryManager.dist` (the suffix `.dist` is forced) and `--output-filename` keeps the exe name `KiCadLibraryManager.exe` that the installer script, the shortcut and the registry values name. After a good build the script **moves that folder to `dist/KiCadLibraryManager`** (after deleting an old one), so `check_frozen_notices(dist/KiCadLibraryManager)`, `/DDISTDIR=`, plan 21-09's `check_installer.py` and the artifact paths stay as planned. `build/` and `dist/` are already ignored.
- `--report` writes the module, DLL and data inventory (useful when a hand test misses a file); `--remove-output` would drop the 411 MB `KiCadLibraryManager.build` folder after a good build (not tried; without it the folder stays under the ignored `build/`).
- Not used: `--deployment` (default keeps Nuitka's protection against a program starting itself with `-c`; the app starts no copy of itself), `--python-flag=-O` (would drop `assert`s the app may rely on), `--lto`, `--onefile-*`.
- **No `--assume-yes-for-downloads`.** The one download Nuitka wants on Windows is handled as follows.

**Dependency Walker (the only non-PyPI download).** Nuitka's source (`DllDependenciesWin32DependsExe.py`) asks, for standalone on Windows, to download `https://dependencywalker.com/depends22_x64.zip` into `<cache>\downloads\depends\<arch>\` and unpack `depends.exe`, then runs it on every extension module; its downloader retries over plain `http://` when the `https://` request fails and checks no hash (`Download.py`) [VERIFIED: read in the archive]. The file today: 468,618 bytes, sha256 `35db68a613874a2e8c1422eb0ea7861f825fc71717d46dabf1f249ce9634b4f1`, containing `depends.exe`, `depends.dll`, `depends.chm`, all dated 2006-10-29 [VERIFIED: downloaded and listed this session]. The cache folder for the 64-bit Python is **`downloads\depends\x86_64\`** (Nuitka's architecture name, not `x64`; a zip placed in `x64` is ignored and the prompt comes back, as happened here). Build script step `ensure_dependency_walker(cache_dir, fetch)`: if `<cache>\downloads\depends\x86_64\depends22_x64.zip` is absent, fetch it with `urllib` over HTTPS only (no fallback); refuse with exit 2 and one line when the sha256 differs; if `depends.exe` exists beside it, trust it only when the zip beside it hashes right (delete both otherwise). Then Nuitka finds the file and never asks. With the cache under `build/nuitka-cache`, `--clean` (which deletes `build/`) means a cold build and a new hash-checked download; a different default cache (`%LOCALAPPDATA%\Nuitka`) would share an unverified copy across projects.

### Q4: code changes, with the exact expressions

All verified in the compiled exe or in a source run of the scratch copy (`selftest passed: 8 checks` from source, 10 compiled).

| Place (as in `main`, quoted verbatim) | Change | Why |
|---|---|---|
| `scan_cache.py:283` `if getattr(sys, "frozen", False):` in `_code_signature` | `if "__compiled__" in globals():` | `sys.frozen` is absent; `__compiled__` is a global of every compiled module. The rest of the branch stays: `importlib.import_module("kicad_lib_manager._build_info").SCAN_CODE_HASH`, `sha256(f"frozen\|{value}")`. The reuse check (second run) passes. Check whether `import sys` is still used elsewhere in the file before keeping it. |
| `collection.py:36-37` `if getattr(sys, "frozen", False) if frozen is None else frozen:` / `return Path(sys.executable if executable is None else executable).resolve().parent` | delete the branch and the two parameters: `_app_dir()` returns `Path(__file__).resolve().parent.parent` (the original expression) | Compiled `__file__` is `<install>\kicad_lib_manager\collection.py`, so this already is the install folder (probe: `file_resolved` ends `...\KiCadLibraryManager.dist\kicad_lib_manager\_probe.py`). `Path(sys.executable)` would be `<install>\python.exe`, a file that does not exist, and its 8.3 short-name form differed from the resolved folder in the probe. Replace the two `_app_dir` frozen tests by the selftest `folder` check below. |
| `procs.py:44` `bundle = getattr(sys, "_MEIPASS", None) if bundle is None else bundle` and the whole `strip_bundle_from_path` | delete the function, its import and call in `main()` (`kicad_lib_manager.py`: `from kicad_lib_manager.procs import strip_bundle_from_path` and `strip_bundle_from_path()`), the four `test_procs.py` tests, the `_internal` fixture there, `tests/test_selftest.py::test_entry_strips_path_and_creates_the_marker_after_require` (keep its marker-after-require half), and the pinned import list of `main()` in `tests/test_python_minimum.py`; fix the module docstring of `procs.py` ("It also keeps the bundle folders of a frozen build off the children's PATH") | PATH is untouched by Nuitka (above). Stripping at the top of `main()` could not remove the PySide6 entry anyway: PySide6 adds it later, when it is imported. The invariant that matters is "no DLL in a PATH folder of the app", and the selftest checks that. |
| `selftest.py:283` `_check_modules(_module_names(frozen=bool(getattr(sys, "frozen", False))))` | `_check_modules(_module_names(frozen="__compiled__" in globals()))` | `_module_names(True)` reads `_build_info.MODULES`; 120 names in the scratch build, all import in the compiled exe. |
| `selftest.py:285` `if getattr(sys, "frozen", False) and sys.platform == "win32":` (marker check) | `if "__compiled__" in globals() and sys.platform == "win32":` | same |
| `selftest.py` new check `folder`, compiled only, one more count | see the code below | Replaces the PATH-strip tests and the `_app_dir` tests with a check on the real build. |
| `scripts/build_installer.py`: `check_frozen_notices` | keep; only the message text `check the datas of packaging/kicad_lib_manager.spec` becomes `check the --include-data options of packaging/nuitka-options.txt` | It searches any folder named `notices` under the app folder; the Nuitka layout `kicad_lib_manager\resources\notices\` satisfies it unchanged (all five files present in the output) |
| `.gitignore` (CRLF; Edit tool) | keep `build/`, `dist/`, `build-env/`, `kicad_lib_manager/_build_info.py` (they cover `build/nuitka`, `build/nuitka-cache`, the report and the `.build`/`.dist` folders); add `nuitka-crash-report.xml`, `*.build/` and `*.dist/` for a Nuitka run started by hand in the repo root | A **failed** Nuitka run writes `nuitka-crash-report.xml` into the working directory (seen in the spike, repo root for the script); the 21-08 acceptance "no untracked file outside .planning" would fail on it. The script should also delete it after a failed freeze. |

The selftest `folder` check (compiled only; prototype, ran in builds 4 to 6):
```python
def _check_install_folder() -> None:
    """Compiled only: APP_DIR is the folder of the exe, and no PATH folder inside it holds a DLL.

    PySide6 puts its own folder on PATH when it is imported, so a child process (git, kicad-cli) inherits it; in the
    compiled app that folder holds only .pyd files and the plugin folders, never a DLL a child could load by name.
    """
    from .collection import APP_DIR

    here = os.path.normcase(str(Path(sys.argv[0]).resolve().parent))
    if os.path.normcase(str(APP_DIR)) != here:
        raise CheckFailed("folder", f"APP_DIR {APP_DIR} is not the folder of the exe {here}")
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if entry and os.path.normcase(os.path.abspath(entry)).startswith(here) and any(Path(entry).glob("*.dll")):
            raise CheckFailed("folder", f"a PATH folder of the app holds a DLL: {entry}")
```
Tests can fake "compiled" without a helper module: `monkeypatch.setattr(scan_cache, "__compiled__", True, raising=False)` makes `"__compiled__" in globals()` true inside that module (a module's globals are its attributes); the earlier `sys.frozen` tests are rewritten that way. A tiny shared `is_compiled()` helper module was prototyped and works too; it is not needed with two consumers (and `scan_cache` would add it to its own source hash).

Per check of the selftest, what Nuitka needed: `start`, `scan`, `icon` (resources beside `__file__`), `guide`, `git` (through `procs`), `reuse`: nothing. `signature`, `modules`, `marker`: the detection expression only. New: `folder`. One more check worth adding for the compiled build only: `notices.read_notices()` returns five non-empty texts (`notices.NOTICES_DIR` is the same `Path(__file__)` pattern as the icon, and the files are in the right folder, but nothing runs it frozen).

Other facts for code reviewers: nothing in the package uses `sys.executable` any more after the change (grep before the change showed only `collection.py`); a test that bans `sys.executable` in the package would keep it that way. The package has no `multiprocessing`, so Nuitka's self-execution protection is irrelevant.

### Q5: the installer without `_internal`

**Current rules (verbatim, `packaging/installer.nsi`):** install `RMDir /r "$INSTDIR\_internal"` (line 142) then `File /r "${DISTDIR}\*.*"` (143); uninstall `Delete "$INSTDIR\${APP_EXE}"` (182), `RMDir /r "$INSTDIR\_internal"` (183), `Delete "$INSTDIR\uninstall.exe"`, shortcuts, `RMDir "$INSTDIR"`. With a flat folder `RMDir /r $INSTDIR` is exactly what Pitfall 6 forbids (the user may pick any folder), so the uninstaller needs the list of what the installer wrote.

**Design (prototyped; the installer compiles with `/WX`):**
1. The build script writes `build/uninstall-files.nsh` from the app folder just before makensis and passes `/DUNINSTALL_LIST=<abs path>`. The generator (tested against the real output, 78 lines for 66 files and 11 folders, no warning) refuses a file name holding `$`, `"`, a backtick or a control character:
```python
NSIS_UNSAFE = re.compile(r'[\x00-\x1f$"`]')

def uninstall_list_text(app_dir: Path) -> str:
    files = sorted(p.relative_to(app_dir) for p in app_dir.rglob("*") if p.is_file())
    if not files:
        raise BuildError("the frozen app folder holds no file")
    for rel in files:
        if NSIS_UNSAFE.search(str(rel)):
            raise BuildError(f"a file name NSIS cannot take safely: {rel}")
    folders = {parent for rel in files for parent in rel.parents if parent != Path(".")}
    lines = ["; written by scripts/build_installer.py from the frozen app folder; do not edit"]
    lines += ['Delete "$INSTDIR\\' + str(rel) + '"' for rel in files]
    lines += ['RMDir "$INSTDIR\\' + str(folder) + '"' for folder in sorted(folders, key=lambda f: (-len(f.parts), str(f)))]
    return "\n".join(lines) + "\n"
```
   (A first draft wrote `f'Delete "$INSTDIR\{rel}"'`; Python 3.14 warns `SyntaxWarning: "\{" is an invalid escape sequence`, so use concatenation or `"\\"`.) Output starts `Delete "$INSTDIR\_bz2.pyd"` and ends with `RMDir "$INSTDIR\PySide6"`, `RMDir "$INSTDIR\kicad_lib_manager"`, `RMDir "$INSTDIR\shiboken6"`; every `RMDir` is non-recursive, so a folder that still holds a user's file stays.
2. In `Section "Uninstall"` replace the first three lines (`Delete ...APP_EXE`, `RMDir /r ..._internal`, `Delete uninstall.exe`) with `!include "${UNINSTALL_LIST}"` followed by `Delete "$INSTDIR\uninstall.exe"`. **Keep the explicit `Delete "$INSTDIR\${APP_EXE}"` line too** (a repeat of a listed file is harmless) so `test_uninstaller_removes_its_own_keys_and_shortcuts`, which counts that line once in the section text, passes unchanged. Add the `UNINSTALL_LIST` `!ifndef` guard beside the other three.
3. **Upgrade and repair.** Files of an older build that the new build no longer has (a renamed `.pyd`, a dropped DLL) would stay and then make the new uninstaller's `RMDir "$INSTDIR"` fail. So in `Section "Install"` before the `File` line, when `$INSTDIR\uninstall.exe` exists:
```nsis
  ${If} ${FileExists} "$INSTDIR\uninstall.exe"
    ExecWait '"$INSTDIR\uninstall.exe" /S _?=$INSTDIR'
    Delete "$INSTDIR\uninstall.exe"
  ${EndIf}
  File /r "${DISTDIR}\*.*"
```
   `_?=` makes the uninstaller run in place so `ExecWait` returns when it is done (the usual NSIS idiom [ASSUMED: from NSIS documentation memory, not run here]); silent mode answers its settings question No, so settings and backups stay; its running-app check cannot fire because the installer's own check ran first. The CI check "upgrade over an older build" and "repair" (plan 21-09) are what proves it; it must compile the older installer with the same `/DUNINSTALL_LIST=`. Alternative if the owner dislikes running the old uninstaller: the installer writes its own file list to a text file and deletes by it on upgrade (more code, a path-traversal check on the list); not prototyped.
4. The `File /r "${DISTDIR}\*.*"` line stays (one `File` line, so `test_no_bundled_git`'s rule on `File` lines holds).

**Tests of `tests/test_installer_text.py` that change** (names and quoted constants are in the file):
- `ALLOWED_RECURSIVE_DELETES` loses `'"$INSTDIR\\_internal"'`; only the two settings folders remain, so `RMDir /r` appears nowhere near `$INSTDIR`.
- `test_upgrade_writes_files_before_the_version`: the assertions `remove = _position(install, 'RMDir /r "$INSTDIR\\_internal"')` and `assert install.count("RMDir /r") == 1` become: the `ExecWait '"$INSTDIR\uninstall.exe" /S _?=$INSTDIR'` line comes before `File /r` which comes before `WriteUninstaller`, and `install.count("RMDir /r") == 0`.
- `test_no_recursive_delete_outside_the_app_folders`: the last assertion (`uninstall.index("RMDir /r \"$INSTDIR\\_internal\"") < uninstall.index('RMDir "$INSTDIR"')`) becomes `uninstall.index('!include "${UNINSTALL_LIST}"') < uninstall.index('RMDir "$INSTDIR"')`; the "no wildcard Delete" and "only one plain `RMDir "$INSTDIR"`" assertions stay (the generated file is not part of the text read).
- `test_no_bundled_git`: its forbidden list names `ExecWait`; allow exactly one, the line above, and keep `nsExec`, `Exec `, `inetc`, `NSISdl`, `InetLoad`, `winget`.
- New tests in `tests/test_build_installer.py` for the generator: every file of a tree gets exactly one `Delete`, every folder one `RMDir`, deepest first; no `*`, no `/r`, no `..`; each line starts `Delete "$INSTDIR\` or `RMDir "$INSTDIR\`; a name with `$` or `"` refuses the build; the app exe is in the list; the makensis argv holds `/DUNINSTALL_LIST=` and the file exists before makensis runs.

### Q6: CI on `windows-latest`

- **MSVC:** the image (Windows Server 2025, image 20261129.346.1) has Visual Studio Enterprise 2022 17.14.37906.3 with `Microsoft.VisualStudio.Workload.NativeDesktop`, `VC.Tools.x86.x64` and Windows SDK 10.0.26100 [CITED: actions/runner-images Windows2025-Readme.md, fetched this session]. Nuitka found the Build Tools here without a Developer Command Prompt (`where cl` finds nothing in the shell that ran the builds, and the build used `cl 14.3`), so no `ilammy/msvc-dev-cmd` step (a third-party action the repo's test forbids) should be needed; that the runner's Enterprise edition is found the same way is [ASSUMED] and is exactly what the first `workflow_dispatch` dry run proves. `--msvc=14.3` makes a missing compiler fail loudly instead of falling back (the help text says the default without MSVC is a MinGW64 download).
- **Time:** the standard runner for a public repository has 4 vCPU and 16 GB [CITED: GitHub docs "Supported runners and hardware resources", via search summary]; the repository is public. A cold `--jobs=4` build took 352 s here on a faster desktop CPU; plan **8 to 12 minutes** for the Nuitka step on the runner [ASSUMED]. The build job's `timeout-minutes: 45` in plan 21-09 is enough (tests about 3 min, pip install about 2 min including the Nuitka sdist, Nuitka 8 to 12, selftests under 1 min, NSIS about 1 min, check_installer a few minutes).
- **Cache:** none. The warm build saved only 1 to 2 minutes, the local cache is 260 MB and a restored cache is one more input that could be poisoned. If wanted later, `actions/cache` (first-party, passes the `uses:` pin test) on `build/nuitka-cache/clcache` keyed by the hash of `requirements-build.txt`.
- **`--assume-yes-for-downloads`:** not needed and not wanted. The script pre-places the hash-checked Dependency Walker zip; every other prompt is answered `no` by the closed stdin. The workflow needs no new step for it, but its network (`dependencywalker.com`) must be reachable from the runner; a failure there is a clear exit-2 line from the script.
- **Python:** `actions/setup-python@v7` with `3.14` gives a standard CPython (Nuitka flavor `CPython Official` is what was measured). Long paths: the runner's checkout path is short; Nuitka's `.build` tree paths reach about 150 characters under `build\nuitka\KiCadLibraryManager.build\` plus the repository path, so a very long local clone path is a possible (untested) failure.

### Q7: start time, Defender, installer size

Covered in the spike results: selftest run time equal (about 1.2 s, 7 runs each), Defender clean for the folder and the installer, installer 24.2 MB (Nuitka) against 24.7 MB (PyInstaller, same commit, current spec) and the earlier spike's 21.6 MB for the hand-trimmed 70 MB PyInstaller folder. The selftest is a poor start-time probe (two windows, scans); no direct "time to first window" was measured. The exe is not byte-reproducible: two builds from the same sources and options produced different `KiCadLibraryManager.exe` hashes (the Windows default of `--reproducible=auto` is "no"), irrelevant because the published SHA-256 is of the one CI-built installer.

### Q8: what else changes in plans 21-08 to 21-12 (read in full or by search)

- **21-08 (first real build, owner checkpoint):** Task 2's "nine build packages" become **four** (Nuitka, setuptools, PySide6-Essentials, shiboken6) plus **one non-PyPI download** with its pinned SHA-256; the checkpoint text must say that Nuitka installs from a source archive (its build backend runs at install) and that the owner needs Visual Studio Build Tools 2022 with the C++ workload (present on this PC; add `Version C compiler: cl (cl 14.3).` from `nuitka --version` as the preflight, refusing with exit 2 when it is missing; the negative form of that line was not seen, so test the check with a fake). Task 1's tracer one-liner asserts `len(p)==9`; Task 3's acceptance `test ! -e env/Lib/site-packages/PyInstaller` becomes `Nuitka`; the SUMMARY records Nuitka, setuptools, makensis and MSVC versions and the Nuitka build time instead of "PyInstaller 1 minute"; the 600000 ms command timeout is too short for a cold local Nuitka build plus pip (about 8 to 10 minutes): run it in the background and wait for the end as the plan already allows. The two `selftest-1.txt`/`-2.txt` lines now say `selftest passed: 10 checks`.
- **21-09 (release workflow, `check_installer.py`):** workflow structure, permissions, pins and the Git-hidden steps are unchanged. `check_installer.py`: the expectations "the exe and `_internal` exist" and "the exe, `_internal` and the shortcut are gone" become the exe, `python314.dll` and `PySide6\` (or any file of the list); the "older installer compiled from the same `dist/KiCadLibraryManager`" step must pass `/DUNINSTALL_LIST=<build/uninstall-files.nsh>`; the repair case (a user note in the install folder kept) and the upgrade case now also exercise the `ExecWait` of Q5. Add `QT_QPA_PLATFORM=offscreen` knowledge already present in the selftest (it sets it itself). `Install NSIS` stays; nothing to install for MSVC.
- **21-10 (docs):** README's `## Development` paragraph names prerequisites: NSIS 3.12+, Visual Studio Build Tools 2022 with the "Desktop development with C++" workload (MSVC 14.3), network for pip and one hash-checked download; CLAUDE.md `## Repository Structure` names `packaging/nuitka-options.txt` instead of "the PyInstaller spec", and `tests/test_docs_split.py::test_claude_md_names_the_installer` pins the literal `packaging/kicad_lib_manager.spec` (quoted in the plan) which becomes `packaging/nuitka-options.txt`; `tests/test_notices.py` per Q2. REQUIREMENTS PKG-01 ("PyInstaller onedir"), the ROADMAP Phase 21 goal and success criterion 1, and STATE wording say Nuitka.
- **21-11 (final checks, owner hand test):** the final fresh `scripts/build_installer.py` run is the first time the whole chain runs twice; the `release.yml` dry run is the first proof of MSVC on the runner (Assumption A12) and of the CI build time. The Q1 trim wording in the plan ("no `opengl32sw.dll`, no Qt translations ... one-line spec revert") now describes Nuitka's default; the revert is not a spec line: if the hand test shows a blank window on a real GPU or VM, the fallback is to add `PySide6\opengl32sw.dll` from the build venv with an `--include-data-files=<site-packages>\PySide6\opengl32sw.dll=opengl32sw.dll` option [ASSUMED: not tried]. The Smart App Control and SmartScreen text is unchanged (the exe is unsigned either way).
- **21-12 (release decision):** no change.
- **Already executed plans that need a follow-up plan:** 21-02 (`strip_bundle_from_path`, its tests, the `main()` import pin), 21-03 (frozen detection in `scan_cache` and `selftest`, `_app_dir`), 21-06 (script, spec, pins file, `test_packaging_files.py`, `test_build_installer.py`: the fake runner's step kinds `pyinstaller` and `version_info.txt` and the nine-pin fixtures), 21-07 (`installer.nsi`, `test_installer_text.py`), 21-01 (`THIRD-PARTY-NOTICES.txt`, `test_notices.py`).
- **Tests of the build script to rewrite** (`tests/test_build_installer.py`, names verbatim): `test_build_runs_every_step_in_order` (kinds list `["venv", "pip install", "pip check", "pip list", "git", "pyinstaller", "selftest", "selftest-reuse", "makensis"...]` becomes two `pip install` kinds, `nuitka`, the dist move and the list file), `test_pyinstaller_failure`, `test_version_info_text_holds_the_version_and_name` and `test_version_info_is_written_before_the_freeze` (removed), the pin fixtures (`PINS`, `test_unpinned_build_requirement_refuses` uses `pyinstaller>=6`, `test_installed_version_differs_from_the_pin` uses `pyinstaller`), plus new ones: options file read and appended version args, stdin closed, `NUITKA_CACHE_DIR` set, Dependency Walker refused on a wrong hash and not fetched when present, crash report removed on failure, `dist/KiCadLibraryManager` exists after the move. `tests/test_packaging_files.py`: `EXPECTED_NAMES` is the four pins; `test_pyinstaller_is_the_measured_version` becomes a Nuitka pin test; the spec tests become options-file tests (`--mode=standalone`, no `--mode=onefile` or `--onefile`, `--windows-console-mode=disable`, `--enable-plugin=pyside6`, icon, the data lines, no `--assume-yes-for-downloads`, `--msvc=` present, entry never listed in the file).

### New pitfalls specific to Nuitka

1. **Unprompted download.** Without the pre-placed zip a build with closed stdin ends `FATAL: Nuitka does not work in '--mode=standalone' ... without dependency walker.`; with a terminal it asks and defaults to Yes. Fix: the script (Q3).
2. **`sys.executable` is fake.** It is `<install>\python.exe`, not present. Never derive the install folder or a child command from it.
3. **PATH.** PySide6's own import prepends `<install>\PySide6` in a compiled run as in a source run. Harmless here (no DLL in that folder); the selftest `folder` check guards it. Do not "fix" it by stripping at the top of `main()`: PySide6 loads later.
4. **Crash report in the working directory** after any failed Nuitka run (`nuitka-crash-report.xml`).
5. **`--msvc` unset:** Nuitka's default without MSVC is a MinGW64 download (help text). Always pass `--msvc=14.3`.
6. **Source-archive install** executes the build backend; use `--no-build-isolation` with a pinned setuptools, or pip fetches unpinned build tools.
7. **Git Bash mangles `/V2`-style arguments** when makensis is started by hand (`Can't open script "C:/Program Files/Git/V2"`); set `MSYS2_ARG_CONV_EXCL='*'`. The build script uses `subprocess` with a list, so it is not affected.
8. **`.build` folder is 411 MB** and the local cache 260 MB: both under the ignored `build/`.

### Assumptions Log (additions)

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A12 | Nuitka finds Visual Studio 2022 Enterprise on `windows-latest` without a Developer Command Prompt step | Q6 | The first dry run fails at the C compiler; fix is a `vcvars` step written as a plain `run:` (no third-party action) |
| A13 | A cold Nuitka step takes 8 to 12 minutes on the 4-vCPU runner | Q6 | Timeout 45 min still holds up to about 25 min; raise it if the dry run is slower |
| A14 | My reading of the Nuitka Runtime Library Exception: an MIT app compiled with Nuitka needs no AGPL text or source offer | Q2 | The owner may want a stricter notice or legal advice; the text is quoted from the archive |
| A15 | The ten Qt plugin DLLs of `imageformats`, `iconengines`, `tls` are not needed by the app (only relevant to the optional lean set; the recommendation keeps them) | Q3 | None while the default set is kept |
| A16 | `ExecWait '"$INSTDIR\uninstall.exe" /S _?=$INSTDIR'` returns after the old uninstaller finished, removes its own list, keeps settings (silent answer No) and leaves only `uninstall.exe` | Q5 | Upgrade leaves stale files or fails; plan 21-09's upgrade and repair checks are the proof; fallback is the file-list design |
| A17 | `dependencywalker.com` keeps serving the same zip and is reachable from the runner | Q3, Q6 | The build stops with a clear exit-2 line; fallback is a cached artifact with the same hash |
| A18 | The negative form of `nuitka --version`'s `Version C compiler:` line when MSVC is missing | Q8 | The preflight check misreads; test with a fake and rely on the compile-time `FATAL` |
| A19 | `opengl32sw.dll` is not needed on real GPUs and VMs (same as A1; Nuitka's default also omits it) | Q8 | Blank or failed window on an odd GPU; hand test D-05 is the check; fallback in Q8 untested |
| A20 | Nuitka 4.4.1 (four days old) is acceptable over 4.3.5 | Q1 | A late 4.4.x regression or a supply-chain surprise; pin is exact, rebuild with 4.3.5 after re-running the spike |

### Open Questions (RESOLVED)

**Resolutions (orchestrator, 2026-12-05):** Q1 `--msvc=14.3`. Q2 the default Qt plugin set. Q3 yes: `requirements-build.txt` carries `--hash=sha256:` lines for the four packages and the build installs with `--require-hashes` (the owner sees the hashes at the package checkpoint). Q4 download the Dependency Walker zip with the pinned SHA-256 into the build's Nuitka cache, never commit it; a hash mismatch refuses the build. Q5 yes: the frozen selftest gains a `notices` check through `notices.read_notices()`.

1. RESOLVED (see Resolutions above): **`--msvc=14.3` or `latest`?** Recommendation: `14.3` (README table: 14.3 is the supported pairing for Python 3.11 to 3.15; a missing version fails). Builds here used `latest`, which resolved to 14.3, and `14.3` was verified accepted in a small build.
2. RESOLVED (see Resolutions above): **Keep the default Qt plugins or take the 4 MB lean set?** Recommendation: default for 3.0.0.
3. RESOLVED (see Resolutions above): **Hash-pin the four build packages (`--require-hashes`)?** Not tested; optional hardening for the owner's checkpoint.
4. RESOLVED (see Resolutions above): **Commit the 468 KB Dependency Walker zip instead of downloading it?** Redistribution terms of that closed-source tool are unknown to me; recommendation: download with the pinned hash, do not commit.
5. RESOLVED (see Resolutions above): **Add `notices.read_notices()` to the frozen selftest?** Recommended (cheap); it is the one data lookup no frozen check covers.

### Superseded by this addendum

Standard Stack (PyInstaller rows, the nine-line `requirements-build.txt`), the Package Legitimacy Audit rows for PyInstaller and its dependencies, the Spike Results table (kept as the baseline), Pattern 2's detection expression, Pattern 3 (PATH strip, `APP_DIR`), Pattern 5's `_internal` bullets and the uninstaller bullet, Pattern 10's PyInstaller and `_internal` wording, Pattern 12 steps 2 and 4 and the spec code example, Pitfall 2, parts of Pitfalls 5 to 7 (`_internal`), Assumptions A1, A2 and A11, the Architecture diagram's "PyInstaller" box and `_internal` lines, the Runtime State Inventory's build-artifact row (adds `build/nuitka-cache/`), the Validation Architecture rows that name the spec and the nine pins, and the Security row "DLL search-path hijack through bundle folders on PATH" (now guarded by the selftest `folder` check rather than a strip). Environment Availability gains one row: **Microsoft C++ build tools (MSVC 14.3), available locally** (Visual Studio Build Tools 2022, toolset 14.39.33519) and on the runner image (Visual Studio Enterprise 2022 17.14), no fallback (a missing compiler blocks the build), and one non-PyPI download (Dependency Walker zip, sha256 above).

### Sources (this addendum)

- Primary (HIGH): the Nuitka 4.4.1 source archive from PyPI (sha256 above): `LICENSE-RUNTIME.txt`, `NOTICE.txt`, `README.rst` (Detecting Nuitka at run time, Standalone: Finding files, Windows standalone program redistribution), `nuitka/freezer/DllDependenciesWin32DependsExe.py`, `nuitka/utils/Download.py`, `setup.py`, `nuitka/build/static_src/HelpersStrings.c`, `hedley.h`, `incbin.h`; `nuitka --help` and `--enable-plugin=pyside6 --help`; PyPI JSON for nuitka, wheel, setuptools; pypistats.org recent downloads; the spike's own builds, probe, selftest runs, makensis `/WX` compile, 7-Zip listing and Defender scans.
- Secondary (MEDIUM): `https://raw.githubusercontent.com/actions/runner-images/main/images/windows/Windows2025-Readme.md` (Visual Studio 2022 Enterprise, SDK, Python, no NSIS); GitHub documentation "Supported runners and hardware resources" (4 vCPU, 16 GB for public repositories, read through a search summary); `https://nuitka.net/changelog/Changelog.html` (4.4 notes, partly read).
- Not used for any claim: the Nuitka commercial pages (the commercial licence concerns the paid add-on, not this build).

### Scratch cleanup

The scratch folder `<temp>/kicad-libmgr-21-nuitka/` (venvs, sources, builds, caches, installers, logs) is deleted at the end of the research. User-level leftovers: pip's cache holds the built Nuitka wheel and the PySide6 wheels, and Nuitka's default cache folder under the local app data may have been touched by the update check of `nuitka --version`. Nothing in `<repo>` changed except this file.
