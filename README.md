# KiCad Library Manager

A PySide6 app that manages a KiCad library collection: it imports vendor parts (Ultra Librarian, SnapEDA, SamacSys and loose files), generates the library tables, checks the atomic rule and pins your libraries in KiCad.
It works on a collection folder you choose and ships no libraries.

![The main window of KiCad Library Manager: the library collection and the KiCad project boxes, the buttons Import Part, Rescan and Commit Changes, and the symbol and footprint libraries of a sample collection with one part that breaks the atomic rule](docs/images/main-window.png)

## Install

Windows 11 is the main platform. There are two ways in: the installer, which needs no Python, and the source route for other systems and for development.

### With the installer (Windows)

1. Download `KiCad-Library-Manager-<version>-setup.exe` and its `.sha256` file from the releases page: https://github.com/sylvanoMTL/kicad-lib-manager/releases
2. Check the download. Open PowerShell in the folder that holds it and run:

   ```powershell
   Get-FileHash .\KiCad-Library-Manager-<version>-setup.exe -Algorithm SHA256
   ```

   The hash it prints must be exactly the one in the `.sha256` file. If the two differ, do not run the installer: download it again.
3. Run the installer. It installs for your Windows account only, needs no administrator rights, and puts the app in `%LOCALAPPDATA%\Programs\KiCad Library Manager` with an entry in the Start menu. At the end it asks whether to start the app and whether to add a desktop shortcut.

**Windows warnings.** The installer and the app are not code-signed, so Windows may warn you. SmartScreen may show "Windows protected your PC": choose **More info**, then **Run anyway**. Smart App Control on Windows 11 blocks unsigned apps and offers no **Run anyway**; it has to be off for this app (Windows Security > App & browser control > Smart App Control), or you use the source route below instead. Check the SHA-256 first, as above, before you get past either warning.

**Git for Windows.** The library catalog downloads, the **Git** menu (commits, saving to GitHub, history) and the Commit steps need Git, from https://git-scm.com/download/win. The installer and the app both say so when Git is missing, and the rest of the app works without it.

**Updating.** When a newer release exists, the log says so once and **Help** shows **Download Version X.Y.Z...**, which opens that release's page in your browser. The app never downloads or installs anything itself: download the new installer, check it the same way and run it over the old one. It asks you to close the app first, and it keeps your settings and your desktop shortcut.

**Uninstalling.** Use Settings > Apps > Installed apps. The uninstaller asks, with No as the default, before it removes your settings, saved scans and backups. It never removes a library collection or KiCad's own settings.

### From source

You need standard CPython 3.14 from python.org (not the MSYS2 Python, because PySide6 does not run on it). Python 3.14 is the minimum (`requires-python` in `pyproject.toml`): on an older Python the app stops at start with one line that names the version it needs.

```powershell
git clone https://github.com/sylvanoMTL/kicad-lib-manager.git
cd kicad-lib-manager
py -3.14 -m venv env
.\env\Scripts\python.exe -m pip install -r requirements.txt
```

Start the app:

```powershell
.\env\Scripts\python.exe kicad_lib_manager.py
```

## First run

The app works on one library collection: a folder that holds `Custom/` with `Symbols/` or `Footprints/` in it. Library tables, imported parts and 3D models all live in that folder.

When the app finds no usable folder it opens the **Set Up Your Library Folder** window before the main window. It offers four buttons:

- **Use KiCad's Folder** takes the folder KiCad's `KICAD_LIB_GITHUB` path variable names.
- **Open Library Collection...** picks a collection folder you already have.
- **New Library Collection...** creates an empty collection.
- **Quit** closes the app and saves nothing.

KiCad finds the libraries through two path variables (KiCad > Preferences > Configure Paths):

- `KICAD_LIB_GITHUB` points to the collection folder.
- `CUSTOM_3DMODEL_DIR` points to `Custom/3DModels/` inside it.

After you switch to another folder the app shows the `Change KiCad path variables?` dialog, with the old and the new value of each variable side by side. **Keep Current Variables** is the default, and nothing is written to KiCad without **Change Variables**. After you change them, restart KiCad so that all your projects use the libraries in the new folder. **Settings > KiCad Path Variables...** shows the same dialog whenever you want to check or change the variables.

## Choosing or creating a collection

- **Open Library Collection...** (Settings > Library Folder) opens a folder that is a collection.
- **New Library Collection...** (Settings > Library Folder) asks for a parent folder and a name and creates `<Name>/Custom/` with `Symbols/`, `Footprints/Atomic_Footprints.pretty/`, `3DModels/`, a `.gitignore` and a `README.md`. `Custom` is its own git repository on branch `main`, and nothing is committed for you.
- **Use KiCad's Folder** and **Recent Library Collections** switch to a folder in one step. **Show Library Folder in Explorer** opens it. All of them are in the same submenu, Settings > Library Folder.

At start the app takes the first of these that passes the folder check: `--library-root`, `KICAD_LIBMGR_ROOT`, the folder you chose last time, KiCad's `KICAD_LIB_GITHUB`. When none does, the first-run window opens.

## Committing and saving your collection

You commit and save a collection from the **Git** menu, without a terminal. It needs Git for Windows (see above) and works on `Custom`, the folder that holds your own libraries.

![The Commit Changes window: three new parts ticked, one of them marked amber because its footprint has no 3D model, the proposed commit message and the Commit button switched off until that part is unticked or fixed](docs/images/commit-changes.png)

- **Git > Commit Changes...** (`Ctrl+Shift+C`) lists what is waiting in `Custom` part by part, with every part ticked, and commits the parts you leave ticked. After an import the Result view has the same Commit step, and **Commit Changes (n)** in the action bar counts the parts that still wait. Nothing is committed until you press **Commit**: Enter and Esc never commit.
- **Git > Remote...** links `Custom` to an empty repository that you created on GitHub, by its https address (**Save Remote**). Nothing is sent by it.
- **Git > Push** sends the commits of `Custom` to that repository, all of them or nothing. **Git > Check Remote** says first what is waiting there. **Git > Pull** brings in the commits that GitHub holds and you do not, only when that is a clean update: when you and GitHub changed the same file, nothing is changed, the app names the files and never mixes two versions of a KiCad library file.
- **Git > History...** lists the commits of `Custom` and the files of each. **Undo This Commit...** gives the files of the selected commit their earlier version again, for example to get back a part whose delete you committed. The app asks first and adds the undo as a new commit, so nothing leaves the history.
- **Git > Git Name and Email...** sets the name and email Git puts on your commits.

When GitHub asks you to sign in, Git opens a browser window: the app never sees, asks for or stores your password or an access key, and it never accepts an address that holds one. The app does not create or delete a repository on GitHub, and the Git menu contacts GitHub only when you press Check Remote, Push or Pull (or Check Address in the Remote window).

## Correcting a part

- A part that was imported wrong is corrected by importing the corrected package again. The import window sees that the part is already in the library and offers the box **Replace the installed part**, never ticked by itself. Ticked, it shows **What differs** (a long value wraps over up to three lines), a **Keep mine** tick on every field (a value you corrected by hand stays when you tick it, and a field you added yourself stays unless you untick it), the old files that go and the files kept for other parts. **Replace Part** makes a backup and replaces the part in one step, and the Result view proposes the commit.
- **Delete Part...** (right-click a part of `Custom` in the Symbols list, or Libraries > Delete Part...) removes one part at a time. The question lists the files, **Keep Part** is its safe default, and files that another part uses stay. Parts already placed from that library in your KiCad projects then show a missing symbol. To get a part back after you committed its delete, use **Undo This Commit...** in Git > History... (Pull does not bring it back).

The User Guide (`F1`), page **Git**, explains each window.

## Development

Install the test dependencies into the virtual environment you run the tests from:

```powershell
.\env\Scripts\python.exe -m pip install -r requirements-dev.txt
```

```powershell
.\env\Scripts\python.exe -m pytest          # quick parallel run, skips the slow tests
.\env\Scripts\python.exe -m pytest --full   # full run, includes the slow tests
.\env\Scripts\python.exe -m pytest -n 0     # serial run, for --pdb, -s and breakpoint()
```

The suite needs no collection: the tests build their own scratch collections. The corpus tests run only when `KICAD_TEST_CORPUS` names a collection folder; otherwise they are deselected and the run reports the count.

To point the app at a scratch or another collection, use `--library-root PATH` or the `KICAD_LIBMGR_ROOT` environment variable. When both are set, the command line wins.

```powershell
.\env\Scripts\python.exe kicad_lib_manager.py --library-root <folder>
```

To keep the app's settings, saved scans, backups and KiCad's settings out of your real ones for a trial, add `--scratch-root PATH` (or set `KICAD_LIBMGR_SCRATCH_ROOT`; the command line wins). The folder also gets a `documents` folder that stands in for your Documents folder, so KiCad's add-on folder and its list of installed add-ons of the trial live there and the real ones are not touched. The folder must exist and be writable, a bad value stops the start with exit code 2, and the first log line names the folder.

Enable the repository hooks once per clone with `git config core.hooksPath .githooks`. See `CLAUDE.md` for the developer guide and `tests/README.md` for markers, timeouts and the isolation rules.

To build the installer, run:

```powershell
.\env\Scripts\python.exe scripts\build_installer.py
```

The script, `scripts/build_installer.py`, compiles the app with Nuitka (standalone mode) into `dist\KiCadLibraryManager` and wraps that folder in an NSIS installer. It needs NSIS 3.12 or newer (found through the `MAKENSIS` environment variable, `PATH` or the standard NSIS folder) and Visual Studio Build Tools 2022 or newer with the "Desktop development with C++" workload (MSVC 14.3 or newer: the build takes the newest MSVC installed, and GitHub's release runner uses its own newer one). The first run also needs network access: the four hash-pinned packages of `requirements-build.txt` go into the separate `build-env` folder, never into `env`, and the build downloads one file, Dependency Walker, which it keeps only when its SHA-256 matches the pinned value. A first build takes several minutes. The outputs are in `dist`: the installer, its `.sha256` file and the release notes. `--no-installer` stops after the compile and the selftest, and `--clean` starts from nothing.

A pushed tag `v<version>` (equal to the version in `kicad_lib_manager/_version.py`) makes GitHub Actions build, check and publish the release; `packaging/RELEASE-CHECKLIST.md` lists the steps and the hand test of the installer.

## Libraries and licences

This tool ships no libraries. The libraries you add to a collection keep their own licences: KiCad's official libraries are CC-BY-SA, and Würth Elektronik's library has its own terms. The test fixtures in this repository are synthetic, built by the tests themselves, not copied from any vendor.

Third-party libraries, such as those of Würth Elektronik or SparkFun, are added with **Libraries > Library Catalog...** (`Ctrl+Shift+L`). For Würth Elektronik (the app's own list) and for a repository you add by its web address, the catalog downloads the public GitHub repository into `ThirdParty/` of your collection and records it in `catalog.json` there. The catalog also lists the libraries of KiCad's add-on list, reviewed by the KiCad team: it reads that list live, keeps the last copy for offline use (marked with its date), and falls back to its own list when it has none. Those libraries, SparkFun among them, are installed, updated and removed the way KiCad's own Plugin and Content Manager does it: into KiCad's add-on folder, recorded in KiCad's list of installed add-ons, so KiCad's manager sees them and you can carry on with it at any time. KiCad must be closed while the catalog changes them, the app backs up KiCad's list before it writes it, and KiCad adds their libraries to its library lists itself at its next start, as its add-on settings say. A package you pinned in KiCad is never updated, the app checks KiCad's list for updates at every start, and the main window shows these libraries in a read-only **KiCad add-ons** group. An older copy of such a library in `ThirdParty/` shows as a second copy that you can remove, and a repository on KiCad's list typed into **Add by URL...** points you to its row. Plugins, colour themes and add-ons from other lists are left to KiCad. Each library keeps its own licence: the catalog shows it before you add the library and never changes it. The app does not commit `catalog.json` for you. Downloading from GitHub needs Git 2.32 or newer.

## Licence

MIT, see the `LICENSE` file. It covers the code of this repository only, not any library you manage with it.
