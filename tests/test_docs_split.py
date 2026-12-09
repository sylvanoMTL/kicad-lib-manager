"""Doc checks for the tool repo (SPLIT-05, SPLIT-06, SPLIT-08): LICENSE, README.md and CLAUDE.md say what
the shipped code does, so the docs and the app cannot drift apart. Reads only the tracked Markdown and text
files and two main_window text constants -- never a library collection. A heading the checks expect but cannot
find fails with an assertion message naming it, never a ValueError.
"""

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent

# Built from pieces so this file never matches the pre-publish scan's own path rules
_PATH_FOLDERS = "|".join(("Users", "Git_Repo_Clones"))
_WORKSTATION_PATH = re.compile(r"(?i)\b[a-z]:[\\/]+(?:" + _PATH_FOLDERS + r")[\\/]")
_GIT_BASH_PATH = re.compile(r"(?i)(?<![\w.])/[a-z]/(?:" + _PATH_FOLDERS + r")/")
_AT_ADDRESS = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+")


def _read(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def _heading_at(text: str, heading: str, start: int = 0) -> re.Match | None:
    """The first line of `text` at or after `start` that is exactly `heading`."""
    return re.compile(r"(?m)^" + re.escape(heading) + r"[ \t]*$").search(text, start)


def _section(text: str, heading: str, *other_headings: str) -> str:
    """The text between `heading` and the next of `other_headings` (or end of file)."""
    found = _heading_at(text, heading)
    assert found is not None, f"missing heading {heading!r}"
    rest = text[found.end():]
    cut = len(rest)
    for other in other_headings:
        match = _heading_at(rest, other)
        if match is not None:
            cut = min(cut, match.start())
    return rest[:cut]


def test_missing_heading_fails_with_its_name():
    with pytest.raises(AssertionError) as caught:
        _section("x", "## Nope")
    assert "## Nope" in str(caught.value)


def test_license_is_mit_for_the_handle():
    text = _read("LICENSE")
    assert text.startswith("MIT License")
    assert "Copyright (c) 2026 sylvanoMTL" in text
    assert "Permission is hereby granted, free of charge" in text
    assert 'THE SOFTWARE IS PROVIDED "AS IS"' in text


README_HEADINGS = (
    "## Install",
    "## First run",
    "## Choosing or creating a collection",
    "## Development",
    "## Libraries and licences",
    "## Licence",
)


def test_readme_covers_install_and_first_run():
    text = _read("README.md")
    for heading in README_HEADINGS:
        assert _heading_at(text, heading) is not None, f"README.md is missing heading {heading!r}"

    install = _section(text, "## Install", *README_HEADINGS)
    for token in ("py -3.14 -m venv env", "requirements.txt"):
        assert token in install, f"Install is missing {token!r}"

    first_run = _section(text, "## First run", *README_HEADINGS)
    for token in (
        "Set Up Your Library Folder",
        "Use KiCad's Folder",
        "Open Library Collection...",
        "New Library Collection...",
        "KICAD_LIB_GITHUB",
        "CUSTOM_3DMODEL_DIR",
    ):
        assert token in first_run, f"First run is missing {token!r}"


def test_readme_libraries_note():
    text = _read("README.md")
    libraries = _section(text, "## Libraries and licences", *README_HEADINGS)
    for token in ("ships no libraries", "CC-BY-SA", "synthetic"):
        assert token in libraries, f"Libraries and licences is missing {token!r}"
    licence = _section(text, "## Licence", *README_HEADINGS)
    assert "MIT" in licence
    assert "LICENSE" in licence


def test_readme_folder_order():
    text = _read("README.md")
    choosing = _section(text, "## Choosing or creating a collection", *README_HEADINGS)
    order = (
        "--library-root",
        "KICAD_LIBMGR_ROOT",
        "the folder you chose last time",
        "KICAD_LIB_GITHUB",
        "first-run window",
    )
    positions = []
    for token in order:
        assert token in choosing, f"Choosing or creating a collection is missing {token!r}"
        positions.append(choosing.index(token))
    assert positions == sorted(positions), "the library-folder order is not stated in order"
    assert "the folder this app runs from" not in text
    assert "the folder the app runs from" not in text


def test_readme_dev_workflow():
    text = _read("README.md")
    development = _section(text, "## Development", *README_HEADINGS)
    for token in (
        "--library-root",
        "KICAD_LIBMGR_ROOT",
        "the command line wins",
        "requirements-dev.txt",
        "KICAD_TEST_CORPUS",
        "needs no collection",
    ):
        assert token in development, f"Development is missing {token!r}"


def test_readme_install_starts_with_the_installer():
    """Orchestrator decision 12, D-07: the installer route comes first, the source route stays."""
    text = _read("README.md")
    install = _section(text, "## Install", *README_HEADINGS)
    assert "### With the installer (Windows)" in install
    assert "### From source" in install
    assert install.index("### With the installer (Windows)") < install.index("### From source")
    installer_route = install[: install.index("### From source")]
    assert installer_route.index("KiCad-Library-Manager-") < install.index("py -3.14 -m venv env")
    for token in (
        "KiCad-Library-Manager-",
        ".sha256",
        "Get-FileHash",
        "-Algorithm SHA256",
        "More info",
        "Run anyway",
        "Smart App Control",
        "https://git-scm.com/download/win",
        "Download Version",
        "%LOCALAPPDATA%\\Programs\\KiCad Library Manager",
        "https://github.com/sylvanoMTL/kicad-lib-manager/releases",
    ):
        assert token in installer_route, f"the installer route is missing {token!r}"
    # the check of the download comes before the Windows warnings (T-21-40)
    assert installer_route.index("Get-FileHash") < installer_route.index("More info")
    # the source route keeps today's commands
    source_route = install[install.index("### From source"):]
    for token in ("py -3.14 -m venv env", "requirements.txt", "kicad_lib_manager.py"):
        assert token in source_route, f"the source route is missing {token!r}"
    # the app never updates itself, and the docs must not say it does
    assert "never downloads or installs" in installer_route


def test_readme_names_the_build_command():
    text = _read("README.md")
    development = _section(text, "## Development", *README_HEADINGS)
    for token in (
        "scripts/build_installer.py",
        "Nuitka",
        "NSIS",
        "Visual Studio Build Tools 2022 or newer",
        "Desktop development with C++",
        "requirements-build.txt",
        "dist",
        "build-env",
        "Dependency Walker",
    ):
        assert token in development, f"Development is missing {token!r}"


RELEASE_CHECKLIST = "packaging/RELEASE-CHECKLIST.md"


def test_release_checklist_holds_the_d05_hand_test():
    text = _read(RELEASE_CHECKLIST)
    assert "## Before the first release: the hand test (D-05)" in text
    assert "## Releasing a version" in text
    for token in (
        "new local Windows user account",
        "Smart App Control",
        "Start menu",
        "first-run",
        "User Guide",
        "import",
        "console",
        "upgrade",
        "Retry",
        "Showing the saved scan",
        "uninstall",
        "collection",
        "v3.0.0",
        "Get-FileHash",
        "OpenGL",
    ):
        assert token in text, f"the release checklist is missing {token!r}"
    assert "workflow_dispatch" in text or "gh workflow run" in text
    # the hand test comes before the release steps
    assert text.index("## Before the first release") < text.index("## Releasing a version")
    # an existing release is never replaced
    assert "never replaced" in text


@pytest.mark.parametrize(
    "relative",
    ["README.md", "LICENSE", "CLAUDE.md", "packaging/RELEASE-CHECKLIST.md", "packaging/release-notes.md"],
)
def test_docs_hold_no_workstation_path(relative):
    text = _read(relative)
    assert _WORKSTATION_PATH.search(text) is None, f"{relative} holds a workstation path"
    assert _GIT_BASH_PATH.search(text) is None, f"{relative} holds a workstation path"
    for address in _AT_ADDRESS.findall(text):
        assert "noreply" in address, f"{relative} holds an email address"


# ── CLAUDE.md (the tool's developer guide) ──────────────────────────────────

CLAUDE_HEADINGS = (
    "## Project Overview",
    "## Repository Structure",
    "## Importing Parts",
    "## Python Environment",
    "## Running the GUI",
    "### GUI Behavior",
    "### Menu Shortcuts",
    "## Running the Tests",
    "## Dev Workflow",
    "## Building and Releasing",
    "## Git Workflow",
)

# They live in the collection docs (scripts/split/collection/CLAUDE.md)
MOVED_HEADINGS = (
    "## KiCad Path Variables",
    "## Library Naming Convention",
    "## Adding a New Library Submodule",
)


def test_claude_md_sections():
    text = _read("CLAUDE.md")
    for heading in CLAUDE_HEADINGS:
        assert _heading_at(text, heading) is not None, f"CLAUDE.md is missing heading {heading!r}"
    for heading in MOVED_HEADINGS:
        assert _heading_at(text, heading) is None, f"CLAUDE.md still has {heading!r}: it belongs to the collection docs"


def test_claude_md_names_the_new_actions():
    from kicad_lib_manager.main_window import MIGRATE_TEXT, SETUP_CHOOSER_TEXT

    text = _read("CLAUDE.md")

    migrate_text = MIGRATE_TEXT.replace("&", "")
    setup_chooser_text = SETUP_CHOOSER_TEXT.replace("&", "")
    assert migrate_text in text
    assert setup_chooser_text in text
    assert "Ctrl+Shift+M" in text
    assert "Ctrl+Shift+K" in text

    gui_behavior = _section(text, "### GUI Behavior", "### Menu Shortcuts")
    assert "KICAD_LIB_GITHUB" in gui_behavior
    assert "another folder" in gui_behavior


def test_claude_md_says_the_program_names_are_read_directly():
    """A13: on Windows the KiCad-open check reads the program names directly, the process list is the fallback."""
    gui_behavior = _section(_read("CLAUDE.md"), "### GUI Behavior", "### Menu Shortcuts")
    assert gui_behavior.count("the program names are read directly") >= 2
    assert "once more when the first read fails" in gui_behavior
    # the catalog sentence names the direct read first, not only a second read of the list
    assert "(the process list is read a second time first)" not in gui_behavior


def test_claude_md_says_locked_ticks_look_greyed():
    # A12: the locked tick boxes are drawn greyed while the names, sources and status keep their colours
    gui_behavior = _section(_read("CLAUDE.md"), "### GUI Behavior", "### Menu Shortcuts")
    assert "drawn greyed" in gui_behavior
    assert "keep their normal colours" in gui_behavior


def test_claude_md_describes_the_library_folder():
    text = _read("CLAUDE.md")
    gui_behavior = _section(text, "### GUI Behavior", "### Menu Shortcuts")
    for token in (
        "New Library Collection...",
        "Open Library Collection...",
        "Use KiCad's Folder",
        "Recent Library Collections",
        "Show Library Folder in Explorer",
        "Library collection",
        "separate from Install Part and Generate Tables",
        "--library-root",
    ):
        assert token in gui_behavior, f"GUI Behavior is missing {token!r}"
    # the window has no button to change the folder: switching is in Settings > Library Folder
    assert "Change Folder..." not in gui_behavior
    assert "new collection" in gui_behavior.casefold()

    # A11: the Library collection box holds no button; Import Part and Rescan sit in the action bar
    assert "it holds no button, so a box with no sentence and no warning is the folder line alone" in gui_behavior
    assert "and, right-aligned, **Import Part...**" not in text
    assert "**Action bar**" in gui_behavior
    assert "**+ Import Part into Custom...**" in gui_behavior
    # A14: Rescan follows the green button, nothing at the right end of the bar
    assert "right after it **Rescan**" in gui_behavior
    assert "on the right **Rescan**" not in gui_behavior
    assert "**Select All / Deselect All**:" in gui_behavior
    assert "**Select All / Deselect All / Rescan**" not in gui_behavior
    assert "is a small button on the" not in gui_behavior
    importing = _section(text, "## Importing Parts", "## Python Environment")
    assert "**+ Import Part into Custom...** button above the trees" in importing
    assert "`Custom` row" not in importing

    # edge SPLIT-08 ordering: four sources in this order, then the first-run window
    assert (
        "`--library-root`, `KICAD_LIBMGR_ROOT`, the folder you chose last time, KiCad's `KICAD_LIB_GITHUB`"
        in gui_behavior
    )
    assert "the folder this app runs from" not in text
    assert "the folder the app runs from" not in text

    running = _section(text, "## Running the GUI", "### GUI Behavior")
    assert "KICAD_LIBMGR_ROOT" in running or "--library-root" in running
    # no shortcut was added for the library folder
    shortcuts = _section(text, "### Menu Shortcuts", "## Running the Tests")
    assert "Library Folder" not in shortcuts
    assert "Library Collection" not in shortcuts


def test_claude_md_names_the_dialog_rule():
    """Phase 18 (A4): the rule of the outcome dialogs, and the refusal line that now says one dialog too."""
    text = _read("CLAUDE.md")
    gui_behavior = _section(text, "### GUI Behavior", "### Menu Shortcuts")
    assert "**Dialogs**" in gui_behavior
    assert "A refusal is one log line at its severity and one dialog" in gui_behavior
    dialogs = next(line for line in gui_behavior.splitlines() if line.startswith("- **Dialogs**"))
    for token in ("log line stays", "Background messages", "one switch"):
        assert token in dialogs, token


def test_claude_md_pin_bullet_says_the_tick_unpins():
    """Phase 19 gap G-01 (D-12): the Pin bullet names the tick and the unpin click; the shortcut row stays."""
    text = _read("CLAUDE.md")
    gui_behavior = _section(text, "### GUI Behavior", "### Menu Shortcuts")
    bullet = next(line for line in gui_behavior.splitlines() if line.startswith("- **Pin Atomic Libraries in KiCad...**"))
    for token in (
        "The item carries a tick when every",
        "a click pins the rest",
        "A click on the ticked item, or `Ctrl+Shift+K`, unpins them",
        "your own pins and the",
        "Unpin Atomic libraries in KiCad?",
        "Unpin Atomic Libraries in KiCad",
        "so the Atomic libraries were not unpinned in KiCad",
        "button only pins",
    ):
        assert token in bullet, f"the Pin bullet is missing {token!r}"
    shortcuts = _section(text, "### Menu Shortcuts", "## Running the Tests")
    assert "- `Ctrl+Shift+K` — Pin Atomic Libraries in KiCad... (Settings)" in shortcuts


def test_claude_md_names_the_new_menu_paths():
    """Phase 19 (MENU-02, MENU-03): the menu path of every moved item, the Now / After dialog and the on-demand item."""
    text = _read("CLAUDE.md")
    gui_behavior = _section(text, "### GUI Behavior", "### Menu Shortcuts")
    for token in (
        "Settings > Library Folder",
        "Libraries > Library Catalog...",
        "also in the Libraries menu",
        "Libraries > Select All",
        "Libraries > Migrate to Atomic Libraries...",
        "Settings > Pin Atomic Libraries in KiCad...",
        "KiCad > Generate Tables",
        "KiCad > Restore Backup...",
        "KiCad Path Variables...",
        "Variable | Now | After",
        "Keep Current Variables",
        "Change Variables",
        "KiCad already uses these folders.",
        "Checking whether KiCad is open...",
        "so the Atomic libraries were not pinned in KiCad",
        "File > Import Part...",
    ):
        assert token in gui_behavior, f"GUI Behavior is missing {token!r}"
    # No moved item keeps its old File-menu place, and the old Yes / No question with No as the default is gone
    for token in ("File menu", "right under Import Part", "No is the default", "nothing is written without Yes"):
        assert token not in gui_behavior, f"GUI Behavior still says {token!r}"
    for old_path in (
        "File > Library Catalog", "File > Restore Backup", "File > Migrate", "File > Pin", "File > Use KiCad",
        "File > Open Library Collection", "File > New Library Collection", "File > Set KiCad",
    ):
        assert old_path not in text, f"CLAUDE.md still says {old_path!r}"
    # The on-demand item is its own bullet: Settings menu, no shortcut, the Already-right variant with Close, the refusal dialog
    item = next(line for line in gui_behavior.splitlines() if line.startswith("- **KiCad Path Variables...**"))
    for token in (
        "(Settings menu, no shortcut)",
        "KiCad already uses these folders.",
        "Close",
        "`KiCad Path Variables` dialog",
        "word for word",
        "_library_actions_busy",
    ):
        assert token in item, f"the KiCad Path Variables... bullet is missing {token!r}"
    # The dialog is the one every caller shows: Keep Current Variables is the default and Esc
    library_folder = next(line for line in gui_behavior.splitlines() if line.startswith("- **Library folder**"))
    assert "Keep Current Variables" in library_folder and "Esc" in library_folder
    dialogs = next(line for line in gui_behavior.splitlines() if line.startswith("- **Dialogs**"))
    assert "Already-right" in dialogs and "on-demand refusals" in dialogs


def test_claude_md_names_the_catalog():
    """Phase 17 (CAT-01, CAT-10, CAT-11): the shortcut, the GUI behaviour and the folders of the library catalog."""
    text = _read("CLAUDE.md")
    gui_behavior = _section(text, "### GUI Behavior", "### Menu Shortcuts")
    for token in (
        "Library Catalog...",
        "Ctrl+Shift+L",
        "(n updates)",
        "catalog.json",
        "ThirdParty",
        "Plugin and Content Manager",
        "Add by URL...",
        "Update available",
        "Problem: folder missing",
        "Problem: not in the catalog",
        "Reinstall This Library",
        "Keep Library",
        "cannot be stopped",
        "Git 2.32",
        "ThirdParty/WurthElektronik",
        "never commits",
    ):
        assert token in gui_behavior, f"GUI Behavior is missing {token!r}"

    shortcuts = _section(text, "### Menu Shortcuts", "## Running the Tests")
    assert "- `Ctrl+Shift+L` — Library Catalog..." in shortcuts

    structure = _section(text, "## Repository Structure", "## Importing Parts")
    assert "`catalog/`" in structure
    assert "`scripts/catalog/`" in structure

    running = _section(text, "## Running the Tests", *CLAUDE_HEADINGS)
    assert "file://" in running and "network" in running


def test_readme_names_the_new_menu_paths():
    """Phase 19 (MENU-02, MENU-03): README names the Settings and Libraries menus and the Now / After dialog."""
    text = _read("README.md")
    first_run = _section(text, "## First run", *README_HEADINGS)
    assert "`Change KiCad path variables?`" in first_run
    assert "Keep Current Variables" in first_run and "Change Variables" in first_run
    assert "No is the default" not in text and "Yes" not in first_run

    choosing = _section(text, "## Choosing or creating a collection", *README_HEADINGS)
    assert choosing.count("Settings > Library Folder") >= 2
    assert "**Open Library Collection...** (Settings > Library Folder)" in choosing
    assert "**New Library Collection...** (Settings > Library Folder)" in choosing
    assert "Change Folder..." not in text
    assert "same submenu" in choosing

    libraries = _section(text, "## Libraries and licences", *README_HEADINGS)
    assert "**Libraries > Library Catalog...** (`Ctrl+Shift+L`)" in libraries

    assert "File menu" not in text
    for old_path in (
        "File > Library Catalog", "File > Restore Backup", "File > Migrate", "File > Pin", "File > Use KiCad",
        "File > Open Library Collection", "File > New Library Collection", "File > Set KiCad",
    ):
        assert old_path not in text, f"README.md still says {old_path!r}"


def test_readme_names_the_catalog():
    text = _read("README.md")
    libraries = _section(text, "## Libraries and licences", *README_HEADINGS)
    for token in ("Library Catalog...", "ThirdParty", "catalog.json", "own licence"):
        assert token in libraries, f"Libraries and licences is missing {token!r}"


def test_docs_name_kicads_add_on_list():
    """Plans 17-22 to 17-25 and 17-28 to 17-36 (CAT-01, CAT-09, CAT-10, D-33, D-36, D-38 to D-49): the catalog lists
    KiCad's add-on list and installs it the KiCad way; CLAUDE.md says so with the texts as coded."""
    text = _read("CLAUDE.md")
    gui_behavior = _section(text, "### GUI Behavior", "### Menu Shortcuts")
    for token in (
        "KiCad's add-on list",
        "repository.kicad.org",
        "SHA-256",
        "Listed in",
        "Names in KiCad",
        "Reading KiCad's add-on list...",
        "Showing KiCad's add-on list from",
        "Refreshing the library list",
        "on disk",
        "Libraries that leave your scan",
        "Libraries that leave KiCad",
        "install size",
        "pinned",
        "newest KiCad",
        "lib_auto_add",
        "KiCad adds",
    ):
        assert token in gui_behavior, f"GUI Behavior is missing {token!r}"
    readme = _section(_read("README.md"), "## Libraries and licences", *README_HEADINGS)
    assert "KiCad's add-on list" in readme, "Libraries and licences is missing \"KiCad's add-on list\""


def test_docs_install_kicads_list_the_kicad_way():
    """Plan 17-37 (D-45, CAT-09, CAT-10 as reworded 2026-11-30): KiCad's list installs where KiCad's manager sees it."""
    text = _read("CLAUDE.md")
    gui_behavior = _section(text, "### GUI Behavior", "### Menu Shortcuts")
    for token in (
        "installed_packages.json",
        "3rdparty",
        "KICAD<n>_3RD_PARTY",
        "Installed in KiCad",
        "Problem: second copy",
        "KiCad add-ons",
        "plugins, colour themes",
    ):
        assert token in gui_behavior, f"GUI Behavior is missing {token!r}"
    readme = _section(_read("README.md"), "## Libraries and licences", *README_HEADINGS)
    assert "KiCad's add-on folder" in readme, "Libraries and licences is missing \"KiCad's add-on folder\""
    for old in ("Plugin and Content Manager is never touched", "Plugin and Content Manager is left alone"):
        assert old not in text, f"CLAUDE.md still says {old!r}"
        assert old not in _read("README.md"), f"README.md still says {old!r}"


def test_docs_name_the_scratch_switch_where_library_root_is():
    """Plan 17-27 (D-35): the scratch switch is documented beside --library-root, and the owner checks use it."""
    text = _read("CLAUDE.md")
    running = _section(text, "## Running the GUI", "### GUI Behavior")
    for token in ("--scratch-root", "KICAD_LIBMGR_SCRATCH_ROOT", "exit code 2", "first log line", "documents"):
        assert token in running, f"Running the GUI is missing {token!r}"
    assert "documents" in _read("README.md"), "README.md does not say the scratch folder holds documents"
    workflow = _section(text, "## Dev Workflow", *CLAUDE_HEADINGS[CLAUDE_HEADINGS.index("## Dev Workflow") + 1:])
    assert "--scratch-root" in workflow and "$env:APPDATA" in workflow
    readme = _read("README.md")
    assert "--scratch-root" in readme and "KICAD_LIBMGR_SCRATCH_ROOT" in readme
    for relative in ("CLAUDE.md", "README.md"):
        assert not _WORKSTATION_PATH.search(_read(relative)) and not _GIT_BASH_PATH.search(_read(relative))


def test_tests_readme_lists_the_catalog_slow_modules():
    text = _read("tests/README.md")
    command = _section(text, "### Publishing-control tests that CI does not run", "## Timeouts")
    for module in (
        "test_catalog_tracer.py",
        "test_catalog_gitnet_git.py",
        "test_catalog_ops_git.py",
        "test_wurth_to_catalog.py",
    ):
        assert module in command, f"the publish command is missing {module}"
        assert (REPO_ROOT / "tests" / module).is_file(), f"{module} does not exist"
    assert "file://" in command and "never the network" in command


def test_claude_md_dev_workflow():
    text = _read("CLAUDE.md")
    workflow = _section(text, "## Dev Workflow", *CLAUDE_HEADINGS)
    for token in (
        "--library-root",
        "KICAD_LIBMGR_ROOT",
        "the command line wins",
        "KICAD_TEST_CORPUS",
        "KICAD_TEST_HIDE_KICAD",
        "scratch",
        "needs no collection",
        "CLAUDE.local.md",
    ):
        assert token in workflow, f"Dev Workflow is missing {token!r}"

    running = _section(text, "## Running the Tests", *CLAUDE_HEADINGS)
    for token in ("corpus", "needs_kicad", "check_skip_budget.py"):
        assert token in running, f"Running the Tests is missing {token!r}"


def test_claude_md_git_workflow():
    text = _read("CLAUDE.md")
    git = _section(text, "## Git Workflow", *CLAUDE_HEADINGS)
    for token in (
        "Claude-Session",
        "Co-Authored-By",
        "noreply",
        "core.hooksPath .githooks",
        "prepublish_scan.py",
    ):
        assert token in git, f"Git Workflow is missing {token!r}"
    # the release workflow runs for tags only; the quick CI run is unchanged
    assert "release.yml" in git
    assert "tags only" in git


def test_claude_md_names_the_installer():
    text = _read("CLAUDE.md")
    for token in (
        "## Building and Releasing",
        "scripts/build_installer.py",
        "scripts/check_installer.py",
        "packaging/installer.nsi",
        "packaging/detect.nsh",
        "packaging/nuitka-options.txt",
        "packaging/release-notes.md",
        "packaging/RELEASE-CHECKLIST.md",
        "requirements-build.txt",
        ".github/workflows/release.yml",
        "Nuitka",
        "MSVC",
        "--selftest",
        "_version.py",
        "notices.py",
        "release_check.py",
        "running_marker.py",
        "selftest.py",
        "Download Version",
        "https://git-scm.com/download/win",
        "Licences...",
        "build-env/",
    ):
        assert token in text, f"CLAUDE.md is missing {token!r}"

    structure = _section(text, "## Repository Structure", *CLAUDE_HEADINGS)
    for token in ("_version.py", "notices.py", "release_check.py", "running_marker.py", "selftest.py", "packaging/"):
        assert token in structure, f"Repository Structure is missing {token!r}"

    gui_behavior = _section(text, "### GUI Behavior", "### Menu Shortcuts")
    for token in ("**About**", "**New version**", "**Git missing at start**", "Download Version"):
        assert token in gui_behavior, f"GUI Behavior is missing {token!r}"
    # D-03 and D-04: a log line and a Help item, never a download and never a dialog
    assert "never a download" in gui_behavior
    assert "no dialog" in gui_behavior

    running = _section(text, "## Running the GUI", *CLAUDE_HEADINGS)
    assert "--selftest" in running

    # D-01 and D-02: the displayed name changed, the internal identifiers did not
    assert "KiCad Library Manager" in text
    assert "KiCadExtLibManager" not in text or "kicad_lib_manager" in text


def test_claude_md_build_section_states_the_rules():
    text = _read("CLAUDE.md")
    section = _section(text, "## Building and Releasing", *CLAUDE_HEADINGS)
    for token in (
        "Nuitka standalone",
        "MSVC 14.3 or newer",
        "Visual Studio Build Tools 2022 or newer",
        "NSIS 3.12",
        "--no-installer",
        "--clean",
        "--expect-tag",
        "--print-version",
        "Dependency Walker",
        "SHA-256",
        "build/nuitka-cache",
        "workflow_dispatch",
        "v<version>",
        "v3.0.0",
        "dist/",
        "packaging/RELEASE-CHECKLIST.md",
    ):
        assert token in section, f"Building and Releasing is missing {token!r}"
    # the exit codes of the build command
    for token in ("0 built", "1 a build step failed", "2 a prerequisite is missing or wrong"):
        assert token in section, f"Building and Releasing is missing the exit code text {token!r}"
    # the installer check runs on the CI runner only, never on the owner's own account
    assert "check_installer.py" in section
    assert "never" in section
    assert "your own account" in section or "owner's account" in section
    # no installer and no compiled app are started by a test or by the build's author on this account
    assert "never started by a test" in section


def test_docs_name_no_pyinstaller():
    for relative in ("README.md", "CLAUDE.md"):
        assert "pyinstaller" not in _read(relative).casefold(), f"{relative} names PyInstaller"


# ── Phase 22, plan 22-22: the Git menu and correcting a part ────────────────

_PHASE_22_MODULES = (
    "counts.py", "gittexts.py", "gitops.py", "gitstate.py", "gitconfig.py", "gitaddress.py", "gitsync.py", "gitundo.py",
    "pending.py", "usage.py", "delete_part.py", "replace.py",
    "commit_host.py", "commit_changes_dialog.py", "git_identity_dialog.py", "history_dialog.py", "remote_dialog.py",
    "git_step_dialog.py", "delete_part_dialog.py", "part_deleted_dialog.py", "replace_box.py", "path_text.py",
)

_COLLECTION_TEMPLATES = (
    "scripts/catalog/collection/README.md", "scripts/catalog/collection/CLAUDE.md",
    "scripts/split/collection/README.md", "scripts/split/collection/CLAUDE.md",
)


def test_readme_names_the_git_menu():
    text = _read("README.md")
    for token in (
        "Git > Commit Changes...", "Git > Remote...", "Git > Push", "Git > Pull", "Git > Check Remote", "Git > History...",
        "Git > Git Name and Email...", "Ctrl+Shift+C", "Commit Changes (n)", "Delete Part...", "Replace the installed part",
        "Replace Part", "Keep mine", "Keep Part",
    ):
        assert token in text, f"the README does not name {token!r}"
    # the sentence that the app never sees a password, and where the sign-in happens
    assert "never sees, asks for or stores your password" in text and "browser window" in text
    # the Git paragraph of the install part names the Git menu
    assert "**Git** menu" in _section(text, "### With the installer (Windows)", "### From source")
    # the new sections come in the order of the story: collection, commit and save, correct
    assert text.index("## Choosing or creating a collection") < text.index("## Committing and saving your collection")
    assert text.index("## Committing and saving your collection") < text.index("## Correcting a part")


def test_claude_md_names_the_phase_22_modules():
    structure = _section(_read("CLAUDE.md"), "## Repository Structure", "## Importing Parts")
    for module in _PHASE_22_MODULES:
        assert f"`{module}`" in structure or f"`importer/{module}`" in structure, f"{module} is not in Repository Structure"
        assert any((REPO_ROOT / "kicad_lib_manager").rglob(module)), f"{module} does not exist"
    # which module may reach the user's remote
    assert "`gitsync.py` — the only module that lets Git talk to the user's own remote" in structure
    assert "never the catalog's" in structure


def test_claude_md_menu_bar_and_dialog_rules_of_the_git_phase():
    text = _read("CLAUDE.md")
    bar = _section(text, "### Menu Bar", "### Menu Shortcuts")
    assert "- **Git**: Commit Changes..., Check Remote, Push, Pull, Remote..., History..., Git Name and Email..." in bar
    assert "Delete Part..." in bar and "- **Libraries**: " in bar
    assert "`Ctrl+Shift+C` — Commit Changes... (Git)" in _section(text, "### Menu Shortcuts", "## Running the Tests")
    for token in ("tests/test_git_surfaces.py", "one-surface rule", "plain_tip", "`Check Remote`, `Push` or `Pull`", "`Replace Part`"):
        assert token in text, f"the Dialogs bullet is missing {token!r}"


_DEFERRED_FEATURES = (
    "creates the repository", "creates a repository", "create the repository for you", "creates your repository",
    "checks github at start", "checks the remote at start", "checks your remote at start", "when the app starts it asks github",
    "type your token", "paste your token", "enter your token", "enter your password", "type your password", "paste your password",
    "delete several parts", "delete more than one part", "delete all the parts", "deletes several parts",
    "delete the selected parts", "pushes the parent repository for you",
)


def test_docs_promise_no_deferred_feature():
    """Nothing describes a feature the app does not have: no repository made on GitHub, no check of the remote at start,
    no typed token or password, no deletion of several parts at once."""
    import html

    from kicad_lib_manager.widgets.help_dialog import HELP_PAGES

    texts = {relative: _read(relative) for relative in ("README.md", "CLAUDE.md", "packaging/release-notes.md", *_COLLECTION_TEMPLATES)}
    for key, page in HELP_PAGES.items():
        texts[f"help page {key}"] = html.unescape(re.sub(r"<[^>]+>", " ", page))
    for where, text in texts.items():
        flat = " ".join(text.split()).casefold()
        for phrase in _DEFERRED_FEATURES:
            assert phrase not in flat, f"{where} promises {phrase!r}"
    # and what the guide does say about them is the other way round
    git = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", HELP_PAGES["git"])).split())
    assert "never creates, renames or deletes anything on GitHub" in git
    assert "this app never asks for, sees or stores your password" in git
    assert "One part at a time" in " ".join(html.unescape(re.sub(r"<[^>]+>", " ", HELP_PAGES["library_tree"])).split())


@pytest.mark.parametrize("relative", _COLLECTION_TEMPLATES)
def test_the_collection_templates_say_to_commit_in_the_app(relative):
    text = _read(relative)
    assert "Git > Commit Changes..." in text, f"{relative} still tells the user to commit in Custom by hand"
    assert "Git > Push" in text or relative.endswith("CLAUDE.md") and "Git > Push" in text
    # the parent repository stays a step outside the app, and the templates say so
    assert "parent" in text


def test_the_release_texts_name_the_git_menu():
    notes = _read("packaging/release-notes.md")
    assert "Git > Commit Changes..." in notes and "never asks for your GitHub password" in notes
    checklist = _read("packaging/RELEASE-CHECKLIST.md")
    assert "Commit Changes (1)" in checklist and "Replace the installed part" in checklist


def test_tests_readme_lists_the_phase_22_slow_modules():
    text = _read("tests/README.md")
    for module in (
        "test_pending_git.py", "test_delete_part_git.py", "test_replace_git.py", "test_gitconfig.py", "test_history.py",
        "test_gitsync_git.py", "test_gitsync_pull.py", "test_commit_changes_git.py", "test_main_window_commit_button.py",
    ):
        assert module in text, f"tests/README.md does not list {module}"
        assert (REPO_ROOT / "tests" / module).is_file(), f"{module} does not exist"
    assert "never reaches a real remote" in text and "GIT_CONFIG_GLOBAL" in text and "account-wide Git settings" in text


@pytest.mark.parametrize("relative", [*_COLLECTION_TEMPLATES, "tests/README.md"])
def test_the_phase_22_docs_hold_no_workstation_path_or_address(relative):
    text = _read(relative)
    assert _WORKSTATION_PATH.search(text) is None and _GIT_BASH_PATH.search(text) is None, relative
    for address in _AT_ADDRESS.findall(text):
        assert "noreply" in address, f"{relative} holds an email address"
