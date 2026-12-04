"""Walk the main window's menu bar as plain paths (Phase 19).

Imported as `from menu_helpers import menu_actions, menu_layout`, like the other fixture modules. A path is the
plain text of every menu on the way joined by " > " ("Settings > Library Folder > Open Library Collection...");
a separator is "---". The Recent Library Collections submenu is listed as one entry and never descended: its
entries are the remembered folders, not menu layout.
"""

import re

RECENT_OBJECT_NAME = "menuRecentCollections"
SEPARATOR = "---"


def plain_text(text: str) -> str:
    """The text a person reads: a single & (the mnemonic marker) is dropped, && is a literal &."""
    return re.sub(r"&(&?)", lambda match: "&" if match.group(1) else "", text)


def top_menus(window) -> list:
    """The QMenu of every title of the menu bar, in bar order."""
    return [action.menu() for action in window.menuBar().actions()]


def _walk(menu, prefix: str, out: list) -> None:
    for action in menu.actions():
        if action.isSeparator():
            out.append((f"{prefix} > {SEPARATOR}", action))
            continue
        path = f"{prefix} > {plain_text(action.text())}"
        out.append((path, action))
        submenu = action.menu()
        if submenu is not None and submenu.objectName() != RECENT_OBJECT_NAME:
            _walk(submenu, path, out)


def _entries(window) -> list:
    out: list = []
    for bar_action in window.menuBar().actions():
        _walk(bar_action.menu(), plain_text(bar_action.text()), out)
    return out


def menu_layout(window) -> list[str]:
    """Every entry under the menu bar in order: items, separators ("File > ---") and submenus followed by their entries."""
    return [path for path, _action in _entries(window)]


def menu_actions(window) -> dict:
    """Path -> QAction for every entry that is not a separator, in layout order (a submenu maps to its menuAction)."""
    return {path: action for path, action in _entries(window) if not action.isSeparator()}
