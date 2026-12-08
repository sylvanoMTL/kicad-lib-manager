"""The main window's menu bar reads File / Libraries / Git / KiCad / Settings / Help (Phase 19, MENU-01 to MENU-03; Git: Phase 22).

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

from kicad_lib_manager import main_window, settings
from kicad_lib_manager.collection import Source
from kicad_lib_manager.models import ScanResult

SHOW_PLAIN = plain_text(main_window.SHOW_FOLDER_TEXT)

# The UI-SPEC Layout block as menu_layout flattens it: items and separators, not the five menu titles; the Library
# Folder submenu is one entry followed by its own, the Recent submenu one entry and not descended (38 entries;
# every plan of Phase 22 that adds a Git or Libraries item extends this list and its count)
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
    "Libraries > Delete Part...",
    "Libraries > ---",
    "Libraries > Library Catalog...",
    "Git > Commit Changes...",
    "Git > ---",
    "Git > Check Remote",
    "Git > Push",
    "Git > Pull",
    "Git > Remote...",
    "Git > ---",
    "Git > History...",
    "Git > Git Name and Email...",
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
    "Help > Download Version...",
    "Help > ---",
    "Help > About",
]

# The twelve shortcuts (the eleven of D-07 and Ctrl+Shift+C of Phase 22), portable text -> path; no other action carries one
EXPECTED_SHORTCUTS = {
    "Ctrl+I": "File > Import Part...",
    "Ctrl+Q": "File > Exit",
    "Ctrl+Shift+R": "Libraries > Rescan Libraries",
    "Ctrl+Shift+A": "Libraries > Check Atomic Parts...",
    "Ctrl+Shift+M": "Libraries > Migrate to Atomic Libraries...",
    "Ctrl+Shift+L": "Libraries > Library Catalog...",
    "Ctrl+Shift+C": "Git > Commit Changes...",
    "Ctrl+G": "KiCad > Generate Tables",
    "Ctrl+R": "KiCad > Restore Backup...",
    "Ctrl+K": "Settings > Set KiCad Footprint Path...",
    "Ctrl+Shift+K": "Settings > Pin Atomic Libraries in KiCad...",
    "F1": "Help > User Guide",
}

# The mnemonic letters of the UI-SPEC table: the bar, then every menu and submenu, in item order
MNEMONICS = {
    "": ["F", "L", "G", "K", "S", "H"],
    "File": ["I", "X"],
    "Libraries": ["R", "S", "D", "A", "M", "P", "C"],
    "Git": ["C", "K", "P", "L", "R", "H", "N"],
    "KiCad": ["G", "R"],
    "Settings": ["L", "F", "V", "P"],
    "Settings > Library Folder": ["O", "N", "K", "L", "H"],
    "Help": ["U", "V", "A"],
}

# The actions moved from the old File menu or kept: path -> attribute of the window (the Recent submenu is a menu)
SAME_OBJECTS = {
    "File > Import Part...": "_act_import",
    "Libraries > Rescan Libraries": "_act_rescan",
    "Libraries > Check Atomic Parts...": "_act_check_atomic",
    "Libraries > Migrate to Atomic Libraries...": "_act_migrate",
    "Libraries > Delete Part...": "_act_delete_part",
    "Libraries > Library Catalog...": "_act_catalog",
    "Git > Commit Changes...": "_act_commit_changes",
    "Git > Check Remote": "_act_check_remote",
    "Git > Push": "_act_push",
    "Git > Pull": "_act_pull",
    "Git > Remote...": "_act_remote",
    "Git > History...": "_act_history",
    "Git > Git Name and Email...": "_act_git_identity",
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
def make_menu_window(qtbot, monkeypatch, tmp_path, make_project, _no_git_state_read):
    """A MainWindow on a scratch collection with a scratch KiCad project; hold_scan=True keeps its first scan running.

    The window's Git read answers a ready state (Git found, Custom a repository with commits, one part waiting), so its
    busy sets keep testing the scan rule and not the missing-Git rule of the guard `_no_git_state_read` (plan 22-08).
    """
    from kicad_lib_manager.gitstate import GitState

    # a remote is set, or rule 9 would disable Check Remote and the busy sets would stop testing the scan rule
    _no_git_state_read.answer = GitState(True, (2, 49, 0), True, "main", False, 1, 0, "github.com/o/r", "github.com")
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


def test_menu_bar_reads_file_libraries_git_kicad_settings_help(make_menu_window):
    window = make_menu_window()
    titles = [plain_text(action.text()) for action in window.menuBar().actions()]
    assert titles == ["File", "Libraries", "Git", "KiCad", "Settings", "Help"]
    menus = top_menus(window)
    assert [menu.objectName() for menu in menus] == [
        "menuFile", "menuLibraries", "menuGit", "menuKiCad", "menuSettings", "menuHelp",
    ]
    assert menus[0] is window._file_menu and menus[1] is window._libraries_menu
    assert menus[2] is window._git_menu and menus[3] is window._kicad_menu
    assert menus[4] is window._settings_menu and menus[5] is window._help_menu
    assert window._git_menu.minimumWidth() == 320
    assert window._library_folder_menu.objectName() == "menuLibraryFolder"
    assert window._recent_menu.objectName() == "menuRecentCollections"
    assert all(menu.toolTipsVisible() for menu in (*menus, window._library_folder_menu, window._recent_menu))


def test_menu_layout_is_the_ui_spec_layout(make_menu_window):
    window = make_menu_window()
    assert len(LAYOUT) == 38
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


# -- Task 2: the enabled states ---------------------------------------------------------------------------------

LOCK_TIP = "Pick a KiCad project first: the ticks are the libraries of that project."
CHECKING_TIP = "Checking the folder..."
SELECT_TIP = "Tick every symbol library and the footprint libraries they link to"
DESELECT_TIP = "Untick every symbol and footprint library"
WAIT_TIP = "Wait for the library catalog to finish."
PATH_VARS_TIP = "Show the KiCad path variables for this library folder, and change them if KiCad points elsewhere"
SCAN_RUNNING = "A scan is already running; request ignored."

# The UI-SPEC state table for a running scan: what is disabled and what stays enabled; the Library Folder entry of
# Settings is the submenu itself and never disabled
DISABLED_DURING_SCAN = {
    "File > Import Part...",
    "Libraries > Rescan Libraries",
    "Libraries > Select All",
    "Libraries > Deselect All",
    "Libraries > Check Atomic Parts...",
    "Libraries > Migrate to Atomic Libraries...",
    "Libraries > Delete Part...",  # writes files of Custom: the busy rules 4 to 7 (plan 22-18)
    "Git > Commit Changes...",
    "Git > Pull",  # writes files of Custom: the busy rules 4 to 7 as Commit Changes (plan 22-16)
    "KiCad > Generate Tables",
    "Settings > Library Folder > Open Library Collection...",
    "Settings > Library Folder > New Library Collection...",
    "Settings > Library Folder > Recent Library Collections",
    "Settings > Library Folder > Use KiCad's Folder",
    "Settings > Set KiCad Footprint Path...",
    "Settings > KiCad Path Variables...",
    "Settings > Pin Atomic Libraries in KiCad...",
}
# Hidden until a newer release is found (D-03); Qt answers "not enabled" for a hidden action, so the scan-state test
# shows it first: what it checks is that a scan never disables it
HIDDEN_AT_START = {"Help > Download Version..."}
ENABLED_DURING_SCAN = {
    "File > Exit",
    "Git > Check Remote",  # asks the remote only after a press, rules 1 to 3 and 9, no busy rule (plan 22-14)
    "Git > Push",  # sends commits only after a press, rules 1 to 3 and 9 to 11, no busy rule, no shortcut (plan 22-15)
    "Git > Remote...",  # links Custom by its web address, local and instant: rules 1 to 3, no busy rule (plan 22-13)
    "Git > History...",  # reads the commits of Custom and writes nothing: rules 1 to 3, no busy rule (plan 22-12)
    "Git > Git Name and Email...",  # reads and writes settings only: rules 1 to 3, no busy rule (plan 22-10)
    "KiCad > Restore Backup...",
    "Libraries > Library Catalog...",
    f"Settings > Library Folder > {SHOW_PLAIN}",
    "Help > User Guide",
    "Help > Download Version...",
    "Help > About",
    "Settings > Library Folder",
}


def own_tooltip(action) -> str:
    """The tooltip an action carries of its own: Qt answers its plain text (without ...) when none is set."""
    text = action.toolTip()
    return "" if text == plain_text(action.text()).replace("...", "") else text


def log_lines(window) -> list[str]:
    return [line.split("] ", 1)[-1] for line in window._log._text.toPlainText().splitlines()]


def assert_select_state(window, *, enabled: bool, tip: str, status: str | None = None):
    """The two buttons and the two menu items agree, and carry the tips of this state."""
    for button, action, own in (
        (window._select_all_btn, window._act_select_all, SELECT_TIP),
        (window._deselect_all_btn, window._act_deselect_all, DESELECT_TIP),
    ):
        assert action.isEnabled() is button.isEnabled() is enabled
        assert own_tooltip(action) == tip == button.toolTip()
        assert action.statusTip() == (status if status is not None else tip or own)


def test_select_actions_follow_the_buttons_in_every_state(qtbot, make_menu_window):
    window = make_menu_window()
    root = window._root
    # A usable project is in the box: enabled, a status tip only
    assert_select_state(window, enabled=True, tip="", status=None)
    assert window._act_select_all.statusTip() == SELECT_TIP
    assert window._act_deselect_all.statusTip() == DESELECT_TIP

    # An empty box: locked, the buttons' lock text as tooltip and status tip
    window._dest_combo.setEditText("")
    window._resolve_project()
    assert_select_state(window, enabled=False, tip=LOCK_TIP)

    # Back to a usable project
    window._use_destination(str(root))
    qtbot.waitUntil(lambda: window._project_check is None, timeout=10000)
    assert_select_state(window, enabled=True, tip="")

    # The folder is being checked: the box holds text and a check is pending
    window._project_check = object()
    try:
        window._refresh_generate_controls()
        assert_select_state(window, enabled=False, tip=CHECKING_TIP)
    finally:
        window._project_check = None
    window._refresh_generate_controls()
    assert_select_state(window, enabled=True, tip="")

    # The catalog's refresh covers the trees: disabled, no tip at all
    window._refreshing = True
    try:
        window._refresh_busy_controls()
        assert_select_state(window, enabled=False, tip="", status="")
    finally:
        window._refreshing = False
    window._refresh_busy_controls()
    assert_select_state(window, enabled=True, tip="")


def test_select_actions_are_disabled_while_a_scan_runs(make_menu_window):
    window = make_menu_window(hold_scan=True)
    try:
        assert window._worker is not None
        assert_select_state(window, enabled=False, tip="", status="")
    finally:
        make_menu_window.release(window)
    assert_select_state(window, enabled=True, tip="")


def test_scan_running_disables_exactly_the_ui_spec_set(qtbot, make_menu_window):
    window = make_menu_window(hold_scan=True)
    try:
        assert window._worker is not None
        actions = menu_actions(window)
        for path in HIDDEN_AT_START:
            assert not actions[path].isVisible()
            actions[path].setVisible(True)
        assert set(actions) == DISABLED_DURING_SCAN | ENABLED_DURING_SCAN
        assert {path for path, action in actions.items() if not action.isEnabled()} == DISABLED_DURING_SCAN
        assert {path for path, action in actions.items() if action.isEnabled()} == ENABLED_DURING_SCAN
    finally:
        make_menu_window.release(window)
    # Idle again: everything but the rows that need more than an idle window is enabled
    qtbot.waitUntil(lambda: window._git_state_task is None, timeout=10000)
    actions = menu_actions(window)
    for path in ("File > Import Part...", "Libraries > Rescan Libraries", "KiCad > Generate Tables", "Git > Commit Changes...",
                 "Settings > Set KiCad Footprint Path...", "Settings > KiCad Path Variables...",
                 "Settings > Pin Atomic Libraries in KiCad...", "Libraries > Check Atomic Parts..."):
        assert actions[path].isEnabled(), path


def test_every_top_level_menu_keeps_an_enabled_item_during_a_scan(make_menu_window):
    window = make_menu_window(hold_scan=True)
    try:
        actions = menu_actions(window)
        for title in ("File", "Libraries", "Git", "KiCad", "Settings", "Help"):
            enabled = [
                path for path, action in actions.items()
                if path.startswith(f"{title} > ") and action.isEnabled() and action.menu() is None
            ]
            assert enabled, title
    finally:
        make_menu_window.release(window)


def test_catalog_work_keeps_the_wait_tips(monkeypatch, make_menu_window):
    window = make_menu_window()
    actions = menu_actions(window)
    waiting = ("File > Import Part...", "Libraries > Rescan Libraries", "KiCad > Generate Tables")
    before = {path: (actions[path].toolTip(), actions[path].statusTip()) for path in waiting}
    monkeypatch.setattr(window, "_catalog_busy", lambda: True)
    window._refresh_busy_controls()
    for path in (*waiting, "Libraries > Migrate to Atomic Libraries..."):
        assert not actions[path].isEnabled(), path
        assert actions[path].toolTip() == actions[path].statusTip() == WAIT_TIP, path
    for path, tip in (
        ("Libraries > Library Catalog...", "Add, update or remove third-party KiCad libraries from GitHub"),
        ("KiCad > Restore Backup...", "Restore a previous sym-lib-table / fp-lib-table backup pair"),
        ("File > Exit", "Close the application"),
    ):
        assert actions[path].isEnabled(), path
        assert actions[path].toolTip() == actions[path].statusTip() == tip, path
    # The wait ends: the tips they had come back
    monkeypatch.setattr(window, "_catalog_busy", lambda: False)
    window._refresh_busy_controls()
    for path in waiting:
        assert actions[path].isEnabled(), path
        assert (actions[path].toolTip(), actions[path].statusTip()) == before[path], path


class _BusyCatalog:
    """A stand-in for the catalog window while a job runs."""

    def is_job_running(self) -> bool:
        return True

    def is_finishing(self) -> bool:
        return False

    def holds_download(self) -> bool:
        return False


def test_path_variables_item_follows_the_library_folder_items(make_menu_window):
    window = make_menu_window()
    assert window._act_path_vars.isEnabled() and window._act_choose_folder.isEnabled()
    states = (
        ("_catalog", _BusyCatalog(), None),
        ("_path_var_busy", True, False),
        ("_import_dialog", object(), None),
        ("_migration_dialog", object(), None),
    )
    for attribute, busy, idle in states:
        setattr(window, attribute, busy)
        try:
            window._refresh_library_actions()
            assert not window._act_path_vars.isEnabled(), attribute
            assert not window._act_choose_folder.isEnabled(), attribute
        finally:
            setattr(window, attribute, idle)
        window._refresh_library_actions()
        assert window._act_path_vars.isEnabled() and window._act_choose_folder.isEnabled(), attribute


def test_path_variables_item_refuses_while_a_scan_runs(make_menu_window, dialogs):
    window = make_menu_window(hold_scan=True)
    try:
        assert window._worker is not None and not window._act_path_vars.isEnabled()
        window._on_path_vars_requested()
        assert log_lines(window).count(SCAN_RUNNING) == 1
        (call,) = dialogs.calls
        assert (call.title, call.lines, call.level) == ("KiCad Path Variables", (SCAN_RUNNING,), "info")
        assert call.parent is window
        # The disabled item does nothing when triggered
        window._act_path_vars.trigger()
        assert log_lines(window).count(SCAN_RUNNING) == 1 and len(dialogs.calls) == 1
    finally:
        make_menu_window.release(window)


def test_path_variables_item_is_silent_in_another_busy_state(make_menu_window, dialogs, monkeypatch):
    window = make_menu_window()
    steps = []
    monkeypatch.setattr(window, "_sync_path_vars", lambda *args, **kwargs: steps.append((args, kwargs)))
    window._import_dialog = object()
    try:
        before = log_lines(window)
        window._on_path_vars_requested()
        assert steps == [] and dialogs.calls == [] and log_lines(window) == before
    finally:
        window._import_dialog = None


def test_path_variables_item_runs_the_requested_step(make_menu_window, monkeypatch):
    window = make_menu_window()
    calls = []
    monkeypatch.setattr(window, "_sync_path_vars", lambda *args, **kwargs: calls.append((args, kwargs)))
    assert window._act_path_vars.isEnabled()
    window._act_path_vars.trigger()
    assert calls == [((), {"requested": True})]
    assert window._act_path_vars.toolTip() == window._act_path_vars.statusTip() == PATH_VARS_TIP


def test_recent_submenu_without_entries_is_disabled(qtbot, make_menu_window):
    window = make_menu_window()
    recent = next(a for a in window._library_folder_menu.actions() if a.menu() is window._recent_menu)
    assert recent is window._recent_menu.menuAction()
    assert not recent.isEnabled()
    assert window._recent_menu.actions() == []

    added = make_collection(make_menu_window.tmp_path / "added")
    settings.add_library_recent(added)
    window._library_folder_menu.aboutToShow.emit()
    assert [x.data() for x in window._recent_menu.actions()] == [str(added)]
    assert recent.isEnabled()
    qtbot.waitUntil(lambda: window._recent_check is None or window._recent_check.is_done(), timeout=30000)


def test_catalog_count_survives_the_move(make_menu_window):
    window = make_menu_window()
    window._addon_update_names = ["A", "B"]
    window._refresh_catalog_action()
    assert window._act_catalog.text() == "Library &Catalog... (2 updates)"
    assert window._libraries_menu.actions()[-1] is window._act_catalog
    window._addon_update_names = ["A"]
    window._refresh_catalog_action()
    assert window._act_catalog.text() == "Library &Catalog... (1 update)"


def test_menus_fit_the_longest_items(make_menu_window):
    window = make_menu_window()
    window._addon_update_names = ["A", "B"]
    window._refresh_catalog_action()
    for menu in (window._libraries_menu, window._settings_menu):
        assert menu.minimumWidth() == 352
        menu.ensurePolished()
        menu.resize(menu.sizeHint())
        assert menu.width() >= 352
        for action in menu.actions():
            assert menu.actionGeometry(action).right() <= menu.width(), plain_text(action.text())


# ── CLAUDE.md states the menu bar and every shortcut (D-07, roadmap criterion 3) ──────────────────────────

CLAUDE_MD = Path(__file__).resolve().parent.parent / "CLAUDE.md"
SHORTCUT_ROW = re.compile(r"^- `([^`]+)` — (.+) \(([^()]+)\)$")
MENU_BAR_BULLET = re.compile(r"^- \*\*(File|Libraries|Git|KiCad|Settings|Help)\*\*: (.+)$")


def claude_md_lines(start: str, end: str) -> list[str]:
    """The lines of CLAUDE.md between the heading `start` and the heading `end` (both exact lines)."""
    lines = CLAUDE_MD.read_text(encoding="utf-8").splitlines()
    assert lines.count(start) == 1, start
    first = lines.index(start) + 1
    return lines[first:lines.index(end, first)]


def test_menu_shortcuts_match_claude_md(make_menu_window):
    window = make_menu_window()
    rows = [line for line in claude_md_lines("### Menu Shortcuts", "## Running the Tests") if line.strip()]
    parsed = []
    for line in rows:
        found = SHORTCUT_ROW.match(line)
        assert found is not None, f"not a shortcut row: {line!r}"
        key, action, brackets = found.groups()
        parsed.append((key, action.rstrip("."), brackets.split(";")[0].strip()))
    assert len(parsed) == 12
    # The keys, in the order of the list (D-07), are the twelve shortcuts of the app
    assert [key for key, _action, _menu in parsed] == list(EXPECTED_SHORTCUTS)
    by_key = {key: (action, menu) for key, action, menu in parsed}
    shortcut_actions = {
        action.shortcut().toString(QKeySequence.SequenceFormat.PortableText): (path, action)
        for path, action in menu_actions(window).items() if not action.shortcut().isEmpty()
    }
    assert set(shortcut_actions) == set(by_key)
    for key, (path, action) in shortcut_actions.items():
        row_action, row_menu = by_key[key]
        assert plain_text(action.text()).rstrip(".") == row_action, key
        assert path.split(" > ")[0] == row_menu, key


def test_claude_md_menu_bar_block_is_the_layout(make_menu_window):
    window = make_menu_window()
    lines = CLAUDE_MD.read_text(encoding="utf-8").splitlines()
    assert lines.count("### Menu Bar") == 1
    assert lines.index("### Menu Bar") < lines.index("### Menu Shortcuts")
    block = [line for line in claude_md_lines("### Menu Bar", "### Menu Shortcuts") if line.strip()]
    found = [MENU_BAR_BULLET.match(line) for line in block]
    assert all(found), block
    assert [match.group(1) for match in found] == ["File", "Libraries", "Git", "KiCad", "Settings", "Help"]
    # What the walked menu bar holds, per menu, in order: the Library Folder entries go in brackets
    shown = {}
    for path in menu_layout(window):
        parts = [plain_text(part) for part in path.split(" > ")]
        if parts[-1] == "---":
            continue
        title, items = parts[0], parts[1:]
        if items == ["Library Folder"]:
            shown.setdefault(title, []).append("Library Folder (")
        elif len(items) == 1:
            shown.setdefault(title, []).append(items[0])
        else:
            shown[title][-1] += items[-1] if shown[title][-1].endswith("(") else ", " + items[-1]
    for title, entries in shown.items():
        entries[:] = [entry + ")" if entry.startswith("Library Folder (") else entry for entry in entries]
    expected = {title: ", ".join(entries) for title, entries in shown.items()}
    expected["Settings"] = expected["Settings"].replace(SHOW_PLAIN, "Show Library Folder in Explorer")
    assert {match.group(1): match.group(2) for match in found} == expected


def test_download_item_starts_hidden(make_menu_window):
    """D-03: the Help item exists from the start, so the layout lists it, but shows only after a newer release was found."""
    window = make_menu_window()
    action = window._act_download_version
    assert not action.isVisible()
    assert plain_text(action.text()) == "Download Version..."
    assert "browser" in action.toolTip()
    assert "browser" in action.statusTip()
