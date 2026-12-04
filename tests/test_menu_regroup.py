"""The main window's menu bar reads File / Libraries / KiCad / Settings / Help (Phase 19, MENU-01 to MENU-03).

Offscreen MainWindow tests. Every moved action is the object it was before, so the busy rules, the tips and the
shortcuts travel with it; the tests walk the real menu bar (tests/menu_helpers.py) and compare it with the layout of
the UI-SPEC. The window is built like the one of test_main_window_root.py: the folder, KiCad's config folder, the
scan and the process list are replaced before it exists, so nothing reads or writes the owner's machine.
"""

import re
import threading
from pathlib import Path

import pytest
from menu_helpers import menu_actions, menu_layout, plain_text, top_menus
from collectionfixtures import make_collection
from PySide6.QtGui import QKeySequence

from kicad_lib_manager import main_window
from kicad_lib_manager.collection import Source
from kicad_lib_manager.models import ScanResult

SHOW_PLAIN = plain_text(main_window.SHOW_FOLDER_TEXT)

# The UI-SPEC Layout block as menu_layout flattens it: items and separators, not the five menu titles; the Library
# Folder submenu is one entry followed by its own, the Recent submenu one entry and not descended (27 entries)
LAYOUT = [
    "File > Import Part...",
    "File > ---",
    "File > Exit",
    "Libraries > Rescan Libraries",
    "Libraries > Select All",
    "Libraries > Deselect All",
    "Libraries > ---",
    "Libraries > Check Atomic Parts...",
    "Libraries > Migrate to Atomic Libraries...",
    "Libraries > ---",
    "Libraries > Library Catalog...",
    "KiCad > Generate Tables",
    "KiCad > Restore Backup...",
    "Settings > Library Folder",
    "Settings > Library Folder > Open Library Collection...",
    "Settings > Library Folder > New Library Collection...",
    "Settings > Library Folder > Use KiCad's Folder",
    "Settings > Library Folder > Recent Library Collections",
    "Settings > Library Folder > ---",
    f"Settings > Library Folder > {SHOW_PLAIN}",
    "Settings > ---",
    "Settings > Set KiCad Footprint Path...",
    "Settings > KiCad Path Variables...",
    "Settings > Pin Atomic Libraries in KiCad...",
    "Help > User Guide",
    "Help > ---",
    "Help > About",
]

# The eleven shortcuts of D-07, portable text -> path; no other action carries one
EXPECTED_SHORTCUTS = {
    "Ctrl+I": "File > Import Part...",
    "Ctrl+Q": "File > Exit",
    "Ctrl+Shift+R": "Libraries > Rescan Libraries",
    "Ctrl+Shift+A": "Libraries > Check Atomic Parts...",
    "Ctrl+Shift+M": "Libraries > Migrate to Atomic Libraries...",
    "Ctrl+Shift+L": "Libraries > Library Catalog...",
    "Ctrl+G": "KiCad > Generate Tables",
    "Ctrl+R": "KiCad > Restore Backup...",
    "Ctrl+K": "Settings > Set KiCad Footprint Path...",
    "Ctrl+Shift+K": "Settings > Pin Atomic Libraries in KiCad...",
    "F1": "Help > User Guide",
}

# The mnemonic letters of the UI-SPEC table: the bar, then every menu and submenu, in item order
MNEMONICS = {
    "": ["F", "L", "K", "S", "H"],
    "File": ["I", "X"],
    "Libraries": ["R", "S", "D", "A", "M", "C"],
    "KiCad": ["G", "R"],
    "Settings": ["L", "F", "V", "P"],
    "Settings > Library Folder": ["O", "N", "K", "L", "H"],
    "Help": ["U", "A"],
}

# The actions moved from the old File menu or kept: path -> attribute of the window (the Recent submenu is a menu)
SAME_OBJECTS = {
    "File > Import Part...": "_act_import",
    "Libraries > Rescan Libraries": "_act_rescan",
    "Libraries > Check Atomic Parts...": "_act_check_atomic",
    "Libraries > Migrate to Atomic Libraries...": "_act_migrate",
    "Libraries > Library Catalog...": "_act_catalog",
    "KiCad > Generate Tables": "_act_generate",
    "KiCad > Restore Backup...": "_act_restore",
    "Settings > Set KiCad Footprint Path...": "_act_set_kicad_path",
    "Settings > Pin Atomic Libraries in KiCad...": "_act_setup_chooser",
    "Settings > Library Folder > Open Library Collection...": "_act_choose_folder",
    "Settings > Library Folder > New Library Collection...": "_act_new_collection",
    "Settings > Library Folder > Use KiCad's Folder": "_act_use_kicad",
    f"Settings > Library Folder > {SHOW_PLAIN}": "_act_open_folder",
    "Libraries > Select All": "_act_select_all",
    "Libraries > Deselect All": "_act_deselect_all",
    "Settings > KiCad Path Variables...": "_act_path_vars",
}


@pytest.fixture
def make_menu_window(qtbot, monkeypatch, tmp_path, make_project):
    """A MainWindow on a scratch collection with a scratch KiCad project; hold_scan=True keeps its first scan running."""
    config_base = tmp_path / "kicad_cfg"
    config_base.mkdir()
    fp_dir = tmp_path / "kicad_fp"
    fp_dir.mkdir()
    gate = threading.Event()
    held = {"on": False}

    def fake_scan(root, progress=None, kicad_fp_dir=None, *, skip=None, checking=None, model_vars=None, prefixes=None):
        if held["on"]:
            gate.wait(10)
        return ScanResult()

    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
    monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
    monkeypatch.setattr(main_window, "scan_all", fake_scan)
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", lambda repo_root, **kwargs: [])
    monkeypatch.setattr(main_window, "kicad_running", lambda: [])

    def make(*, hold_scan: bool = False):
        root = make_collection(tmp_path / "lib")
        make_project(root)  # the library folder is also the KiCad project in the box
        held["on"] = hold_scan
        window = main_window.MainWindow(root, Source.CHOSEN)
        qtbot.addWidget(window)
        if not hold_scan:
            qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        return window

    def release(window):
        """Let a held scan end and wait for it."""
        held["on"] = False
        gate.set()
        qtbot.waitUntil(lambda: window._worker is None, timeout=30000)

    make.release = release
    make.config_base = config_base
    make.tmp_path = tmp_path
    yield make
    held["on"] = False
    gate.set()


def mnemonic(text: str) -> str:
    """The letter after a single & (case-folded to upper), or "" when the text has none."""
    found = re.search(r"(?<!&)&([^&])", text)
    return found.group(1).upper() if found else ""


def test_menu_bar_reads_file_libraries_kicad_settings_help(make_menu_window):
    window = make_menu_window()
    titles = [plain_text(action.text()) for action in window.menuBar().actions()]
    assert titles == ["File", "Libraries", "KiCad", "Settings", "Help"]
    menus = top_menus(window)
    assert [menu.objectName() for menu in menus] == [
        "menuFile", "menuLibraries", "menuKiCad", "menuSettings", "menuHelp",
    ]
    assert menus[0] is window._file_menu and menus[1] is window._libraries_menu
    assert menus[2] is window._kicad_menu and menus[3] is window._settings_menu
    assert menus[4] is window._help_menu
    assert window._library_folder_menu.objectName() == "menuLibraryFolder"
    assert window._recent_menu.objectName() == "menuRecentCollections"
    assert all(menu.toolTipsVisible() for menu in (*menus, window._library_folder_menu, window._recent_menu))


def test_menu_layout_is_the_ui_spec_layout(make_menu_window):
    window = make_menu_window()
    assert len(LAYOUT) == 27
    assert menu_layout(window) == LAYOUT
    # No separator first or last in a menu, never two in a row
    for menu in (*top_menus(window), window._library_folder_menu):
        actions = menu.actions()
        assert not actions[0].isSeparator() and not actions[-1].isSeparator()
        assert not any(a.isSeparator() and b.isSeparator() for a, b in zip(actions, actions[1:]))


def test_moved_actions_are_the_same_objects(make_menu_window):
    window = make_menu_window()
    actions = menu_actions(window)
    for path, attribute in SAME_OBJECTS.items():
        assert actions[path] is getattr(window, attribute), path
    assert actions["Settings > Library Folder > Recent Library Collections"] is window._recent_menu.menuAction()
    assert actions["Settings > Library Folder"] is window._library_folder_menu.menuAction()
    # The action bar's own Import Part action is in no menu
    assert window._import_part_action not in actions.values()


def test_shortcuts_are_unchanged_and_unique(make_menu_window):
    window = make_menu_window()
    actions = menu_actions(window)
    found = [
        (action.shortcut().toString(QKeySequence.SequenceFormat.PortableText), path)
        for path, action in actions.items() if not action.shortcut().isEmpty()
    ]
    assert dict(found) == EXPECTED_SHORTCUTS
    assert len({text for text, _path in found}) == len(found)
    assert all(text != "Ctrl+A" for text, _path in found)
    for path in ("Libraries > Select All", "Libraries > Deselect All", "Settings > KiCad Path Variables..."):
        assert actions[path].shortcut().isEmpty(), path


def test_mnemonics_are_unique_per_menu_and_across_the_bar(make_menu_window):
    window = make_menu_window()
    found = {"": [mnemonic(action.text()) for action in window.menuBar().actions()]}
    menus = {plain_text(action.text()): action.menu() for action in window.menuBar().actions()}
    for title, menu in menus.items():
        found[title] = [mnemonic(a.text()) for a in menu.actions() if not a.isSeparator()]
    # The Recent entry is a submenu of the remembered folders: its letter counts, its entries do not
    found["Settings > Library Folder"] = [
        mnemonic(a.text()) for a in window._library_folder_menu.actions() if not a.isSeparator()
    ]
    assert found == MNEMONICS
    for title, letters in found.items():
        assert len(set(letters)) == len(letters), title
