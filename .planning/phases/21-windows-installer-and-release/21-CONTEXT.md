# Phase 21: Windows Installer and Release - Context

**Gathered:** 2026-12-05
**Status:** Ready for planning

<domain>
## Phase Boundary

Anyone on Windows can install the app from a GitHub release with a per-user installer, and the installed app behaves like the source app. One local command builds the frozen app (PyInstaller onedir) and the NSIS installer; a `v*` tag builds it in GitHub Actions and attaches it to the release with its SHA-256. The installer is per-user with a Start menu shortcut, an uninstaller and upgrade in place, never deletes settings or the library collection, and checks for Git for Windows (advisory). The installed app reuses the saved scan, flashes no console, opens the User Guide and runs an import; it says when a newer GitHub release exists (never installs it), and About shows the Qt/PySide6 LGPL notices that ship with it.

Not in this phase: code signing (D15, FUT-02), an all-users install, a bundled Git, the installer writing KiCad settings or creating a collection, automatic updates, the two pending path-variable todos.

</domain>

<decisions>
## Implementation Decisions

### The app's name in Windows (owner 2026-12-05)
- **D-01:** The app is called **KiCad Library Manager** everywhere the user sees a name: the Start menu shortcut, Apps & features (DisplayName), the installer's pages, the installer file (`KiCad-Library-Manager-<version>-setup.exe`) and the window title (`<folder name> - KiCad Library Manager`, replacing `KiCad External Lib Manager`; `APP_TITLE` in `main_window.py`, About, the catalog window and every test or doc that pins the old title, CLAUDE.md included). The old-Python box already uses this name.
- **D-02:** Internal identifiers stay as they are so nobody loses state: the settings folder and QSettings org `KiCadExtLibManager` (settings.ini, saved scans, backups), the AppUserModelID `KiCadExtLibManager.App`, and the repository / package name `kicad-lib-manager`. Only displayed names change.

### New-version notice (PKG-06, owner 2026-12-05)
- **D-03:** At each start the app checks the GitHub releases of the tool repository (`sylvanoMTL/kicad-lib-manager`, latest non-draft, non-prerelease) in the background, never on the GUI thread and never blocking the start. Offline, rate-limited or any failure: silent (nothing logged). When a newer version than the running one exists: one info log line (for example `KiCad Library Manager 3.1.0 is available on GitHub.`) and the Help menu gets an item `Download Version 3.1.0...` that opens the release page in the browser. Nothing is downloaded or installed, no dialog opens (background messages stay log-only, as for the catalog's `(n updates)`). Same version or older: nothing shown. The check works the same in the source app and the installed app.

### Git missing at start (PKG-03, owner 2026-12-05)
- **D-04:** When the app starts and Git is not found (or is too old for the catalog), it logs one amber warning line at start that says what needs Git (the catalog downloads, the Commit steps) and names the download page `https://git-scm.com/download/win`. No dialog. The buttons and steps that need Git keep their existing behaviour (disabled with the reason as tooltip in the catalog; the Commit step's own message). The installer's own Git page (explain, link the download, let the user continue) stays as decided in research.

### Clean-machine test (owner 2026-12-05)
- **D-05:** The hand test before the first release runs in a **new local Windows user account on the owner's PC**: no per-user Python, no app settings, no KiCad settings in that profile. It covers: install, start from the Start menu, first-run window, a scan, the User Guide, an import, no console window flashing, upgrade in place with a second build, uninstall leaving settings and the collection, SmartScreen's warning as documented. Git stays installed machine-wide there, so the installer's "Git missing" page and the app's D-04 line are checked in the automated build on GitHub Actions (the installer and the frozen app run with Git hidden) and by tests, not by hand.

### Carried forward (decided before this phase)
- **D-06 (changed by the owner 2026-12-05, during plan 21-08, before the first real build):** the freeze tool is **Nuitka**, not PyInstaller. Nuitka standalone (a folder, never onefile) with its PySide6 plugin, built with the local MSVC (Visual Studio Build Tools 2022, present on the owner's PC; the CI runner has MSVC too), PySide6-Essentials only, the build options committed in the repository, the same NSIS installer around the output folder. The PyInstaller pieces already built in plans 21-02, 21-03 and 21-06 (the spec, `requirements-build.txt`, the `sys._MEIPASS` PATH strip, the `sys.frozen` checks, `_internal` in the uninstaller) are replaced by their Nuitka equivalents; everything else of the phase (installer behaviour, Git check, release check, About, selftest checks, release workflow) stays as decided. The earlier wording was: PyInstaller onedir from a committed spec, no onefile, no UPX, PySide6-Essentials; Nuitka only if PyInstaller fails the spike (research D8).
- **D-07:** Unsigned; the README and the release notes describe the SmartScreen warning and how to get past it (D15; SignPath is FUT-02).
- **D-08:** NSIS per-user (`RequestExecutionLevel user`, `$LOCALAPPDATA\Programs\KiCad Library Manager`), Start menu shortcut, registered uninstaller, upgrade in place (asks to close a running app), silent `/S`, advisory Git check (PATH, HKCU and HKLM `GitForWindows` InstallPath with `SetRegView 64`, Program Files), no bundled Git, never writes KiCad settings or creates a collection. The uninstaller removes the program folder and its own registry keys only, and asks (default No) before removing the app's settings; it never offers to delete a library collection.
- **D-09:** Child processes (git, kicad-cli, tasklist) already go through `procs.run_process()` with `CREATE_NO_WINDOW`; the frozen app keeps that.

### Claude's Discretion
- Desktop shortcut: an installer checkbox, off by default. A "Start KiCad Library Manager" tick on the finish page, on by default.
- The version single source (`_version.py` or reading `pyproject.toml` at build time), the build stamp, the frozen-aware saved-scan signature (must be non-empty when frozen), `--selftest`, the spec layout, the local build command (a script under `scripts/`), and the release workflow layout.
- About: shows the running version (not the hard-coded `v1.0`), the tool repository (`github.com/sylvanoMTL/kicad-lib-manager`, not the library collection), the MIT licence and the Qt/PySide6 LGPL notices shipped with the app.
- How the update check compares versions and how it is tested offline (fake responses, no network in tests).

### Reviewed Todos (not folded)
- `2026-12-04-remove-library-clears-path-variable` and `2026-12-04-set-path-variable-without-asking` matched by keyword only; they are catalog / path-variable features, not installer work. They stay pending.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase scope and requirements
- `.planning/ROADMAP.md` § Phase 21: goal, success criteria 1-5, research flags (freeze-tool spike, unverified items) and notes.
- `.planning/REQUIREMENTS.md`: PKG-01 to PKG-07.

### Research
- `.planning/research/SUMMARY.md` § Phase 8 (NSIS installer and frozen build), D8, D15, gaps list.
- `.planning/research/STACK.md`: PyInstaller 6.22.3 and Nuitka measurements, NSIS 3.13.
- `.planning/research/FEATURES.md` § Area 5 (Windows installer and release basics).
- `.planning/research/PITFALLS.md` § Pitfalls 25-30 (freeze and installer traps).

### Code the phase touches
- `kicad_lib_manager.py` (entry, runs `_pyversion.require()` first), `kicad_lib_manager/startup.py` (start sequence), `kicad_lib_manager/main_window.py` (`APP_TITLE`, `_on_about`, Help menu), `kicad_lib_manager/scan_cache.py` (`_code_signature`), `kicad_lib_manager/procs.py` (`run_process`), `kicad_lib_manager/gitops.py` (`find_git`), `kicad_lib_manager/catalog/gitnet.py` (Git version gate), `kicad_lib_manager/app_icon.py` and `kicad_lib_manager/resources/` (icon files for the installer), `kicad_lib_manager/widgets/help_dialog.py` (User Guide), `pyproject.toml` (version 3.0.0), `LICENSE` (MIT), `.github/workflows/ci.yml`.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `procs.run_process()` already adds `CREATE_NO_WINDOW` for every child process.
- `gitops.find_git()` and `catalog/gitnet.py` already find Git and gate its version; the catalog already disables its git buttons with the reason as tooltip.
- `app_icon.py` sets the window icon and AppUserModelID; `resources/app_icon.ico` can be the installer and shortcut icon.
- The catalog's update check (background, silent offline, menu text with a count, log line) is the pattern for D-03.
- `notify` / `MainWindow._notify` and the log panel carry messages; background messages are log-only.

### Established Patterns
- CRLF files (main_window.py, CLAUDE.md, help_dialog.py, models.py, library_scanner.py, kicad_files.py, widgets/library_table.py, most tests/test_main_window*.py) are edited with the Edit tool only.
- Tests never use the network, never open a real dialog or a real Windows box, never read the real KiCad config; docs tests pin CLAUDE.md and help phrases.
- `_code_signature()` returns "" without `.py` files: the frozen app needs another signature (version plus build stamp) or the saved scan is never reused.

### Integration Points
- The About box hard-codes `v1.0` and links the library collection repository; it gets the version and the tool repository.
- CI (`ci.yml`) stays the test workflow; the release workflow is separate and runs on `v*` tags.

</code_context>

<specifics>
## Specific Ideas

- The installer is the owner's main way to run the app after this phase; the source run stays for development.
- The first release is 3.0.0 (pyproject already says so).

</specifics>

<deferred>
## Deferred Ideas

None raised in this discussion.

</deferred>

---

*Phase: 21-windows-installer-and-release*
*Context gathered: 2026-12-05*
