# KiCad Library Manager

A PySide6 app that manages a KiCad library collection: it imports vendor parts (Ultra Librarian, SnapEDA, SamacSys and loose files), generates the library tables, checks the atomic rule and pins your libraries in KiCad.
It works on a collection folder you choose and ships no libraries.

## Install

Windows 11 is the main platform. You need standard CPython 3.14 from python.org (not the MSYS2 Python, because PySide6 does not run on it). Python 3.14 is the minimum (`requires-python` in `pyproject.toml`): on an older Python the app stops at start with one line that names the version it needs.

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

## Libraries and licences

This tool ships no libraries. The libraries you add to a collection keep their own licences: KiCad's official libraries are CC-BY-SA, and Würth Elektronik's library has its own terms. The test fixtures in this repository are synthetic, built by the tests themselves, not copied from any vendor.

Third-party libraries, such as those of Würth Elektronik or SparkFun, are added with **Libraries > Library Catalog...** (`Ctrl+Shift+L`). For Würth Elektronik (the app's own list) and for a repository you add by its web address, the catalog downloads the public GitHub repository into `ThirdParty/` of your collection and records it in `catalog.json` there. The catalog also lists the libraries of KiCad's add-on list, reviewed by the KiCad team: it reads that list live, keeps the last copy for offline use (marked with its date), and falls back to its own list when it has none. Those libraries, SparkFun among them, are installed, updated and removed the way KiCad's own Plugin and Content Manager does it: into KiCad's add-on folder, recorded in KiCad's list of installed add-ons, so KiCad's manager sees them and you can carry on with it at any time. KiCad must be closed while the catalog changes them, the app backs up KiCad's list before it writes it, and KiCad adds their libraries to its library lists itself at its next start, as its add-on settings say. A package you pinned in KiCad is never updated, the app checks KiCad's list for updates at every start, and the main window shows these libraries in a read-only **KiCad add-ons** group. An older copy of such a library in `ThirdParty/` shows as a second copy that you can remove, and a repository on KiCad's list typed into **Add by URL...** points you to its row. Plugins, colour themes and add-ons from other lists are left to KiCad. Each library keeps its own licence: the catalog shows it before you add the library and never changes it. The app does not commit `catalog.json` for you. Downloading from GitHub needs Git 2.32 or newer.

## Licence

MIT, see the `LICENSE` file. It covers the code of this repository only, not any library you manage with it.
