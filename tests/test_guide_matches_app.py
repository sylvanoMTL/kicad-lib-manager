"""The User Guide, the README and the collection templates quote the app: every quoted text is what the app shows (plan 22-22).

A guide that says `Git > Commit Changes...` or `<i>Nothing to commit</i>` has to match the menu and the windows today. The
quotes are read from the pages and checked against the real menu bar of a built main window and against every text the code
holds (string constants and the fixed parts of f-strings and `.format` texts), so a reworded sentence or a renamed item
fails here instead of misleading a reader. What cannot be checked this way is listed in the EXEMPT tables with its reason.
"""

import ast
import html
import re
from pathlib import Path

import pytest
from menu_helpers import menu_actions, plain_text

from kicad_lib_manager.widgets.help_dialog import HELP_PAGES

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "kicad_lib_manager"
ARROW = "→"
APP_MENUS = ("File", "Libraries", "Git", "KiCad", "Settings", "Help")

# Menu paths in the guide that are not the app's own: KiCad's, GitHub's and Windows' menus.
OTHER_PROGRAMS = {
    "KiCad > Preferences > Configure Paths",
    "KiCad > Preferences > Configure Paths...",
    "Tools > Edit Symbol Library Links...",
    "Settings > Apps > Installed apps",
    "Settings > Apps",
    "Settings > Accounts",
    "Settings > Emails",
}

# The pages whose quotes of buttons, tick boxes and sentences are checked against the code (the pages of the story: from the
# README to a collection that is committed, saved and corrected).
STORY_PAGES = ("git", "importing", "library_tree", "library_folder", "selecting", "shortcuts", "migrating", "generating", "installing")

# Bold or italic words that name no control of the app: emphasis, a heading of the page itself or another program's term.
EMPHASIS = {
    "Note:", "Tip:", "Smart App Control", "SmartScreen", "More info", "Run anyway", "From source", "Individual checkbox",
    "Source group checkbox", "Close KiCad first.", "Moving an old project over.", "Picking a project.", "What Generate Tables does.",
    "Why the lists are per project.", "The ticks follow the project.", "The old rows in KiCad's global lists.",
    "KiCad's add-ons stay in KiCad's global lists.", "failure strip", "Select All / Deselect All",
    "Replacing a part that is already installed",  # the heading of a page of this guide
    "Download Version X.Y.Z...", "Library Catalog... (2 updates)", "Skip WurthElektronik",  # the app builds these from a name
    "Settings > Apps > Installed apps",  # Windows' own settings
    "Cross-reference", "auto-detect", "false warnings", "driven by symbols", "scoped per source",
}


def plain(markup: str) -> str:
    """Markup as a reader sees it, on one line."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", markup)).split())


class _Template:
    """A text with placeholders: its fixed pieces in order, and whether the text starts or ends with fixed words."""

    def __init__(self, pieces: list[str | None]):
        self.starts = bool(pieces) and pieces[0] is not None and pieces[0].strip() != ""
        self.ends = bool(pieces) and pieces[-1] is not None and pieces[-1].strip() != ""
        self.pieces = [plain_text(piece) for piece in pieces if piece is not None and piece.strip()]

    def matches(self, quote: str) -> bool:
        if not self.pieces or sum(len(piece.strip()) for piece in self.pieces) < 6:
            return False
        if self.starts and not quote.startswith(self.pieces[0].lstrip()):
            return False
        if self.ends and not quote.endswith(self.pieces[-1].rstrip()):
            return False
        position = 0
        for piece in self.pieces:
            found = quote.find(piece.strip(), position)
            if found < 0:
                return False
            position = found + len(piece.strip())
        return True


class _Strings:
    """Every text the app code holds: whole constants, and the fixed pieces of every f-string and `.format` text."""

    def __init__(self):
        constants: list[str] = []
        self.templates: list[_Template] = []
        for path in sorted(PACKAGE.rglob("*.py")):
            if path.name == "help_dialog.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            inside = {id(part) for node in ast.walk(tree) if isinstance(node, ast.JoinedStr) for part in ast.walk(node)}
            for node in ast.walk(tree):
                if isinstance(node, ast.JoinedStr):
                    self.templates.append(
                        _Template([p.value if isinstance(p, ast.Constant) and isinstance(p.value, str) else None for p in node.values])
                    )
                elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in inside:
                    constants.append(node.value)
                    if "{" in node.value:
                        self.templates.append(_Template(re.split(r"\{[^}]*\}", node.value)))
        self.blob = "\n".join(plain_text(text) for text in constants)

    def holds(self, quote: str) -> bool:
        """The quote is a text of the app: whole or part of a constant, or a text whose fixed pieces it carries in order."""
        return quote in self.blob or any(template.matches(quote) for template in self.templates)


# Quotes the app builds from several variables, so no one text of the code holds them whole; each is checked by its pieces.
COMPOSED = {
    "Changed · 2 rules": ("Changed", " rules"),  # the status word of the library tree, a middle dot and the rule count
    # the message of an undo: one of two words and the first line of the undone commit
    'Undo "Remove LM324N from Atomic_Amplifier_Operational"': ("Undo", "Redo", "Remove LM324N from Atomic_Amplifier_Operational"),
}


@pytest.fixture(scope="module")
def strings() -> _Strings:
    return _Strings()


def _bold(page: str) -> list[str]:
    return [plain(m.group(1)) for m in re.finditer(r"<b>(.*?)</b>", page, re.S) if plain(m.group(1))]


def _italic(page: str) -> list[str]:
    return [plain(m.group(1)) for m in re.finditer(r"<i>(.*?)</i>", page, re.S) if plain(m.group(1))]


def _path(text: str) -> str:
    return " > ".join(part.strip() for part in text.split(ARROW))


def _menu_paths_of_the_guide() -> list[tuple[str, str]]:
    found = []
    for key, page in HELP_PAGES.items():
        for text in _bold(page):
            if ARROW in text and text.split(ARROW)[0].strip() in APP_MENUS + ("Tools", "KiCad"):
                found.append((f"help page {key}", _path(text)))
    return found


_DOC_MENU = re.compile(r"\b(File|Libraries|Git|KiCad|Settings|Help) > ")


def _doc_files() -> list[Path]:
    files = [ROOT / "README.md", ROOT / "CLAUDE.md", *sorted((ROOT / "packaging").glob("*.md"))]
    for folder in ("scripts/catalog/collection", "scripts/split/collection"):
        files += sorted((ROOT / folder).glob("*.md"))
    return [path for path in files if path.is_file()]


def _unknown_menu_paths_of_the_docs(menu: set[str]) -> tuple[int, list[str]]:
    """How many `Menu > Item` quotes the docs hold, and those that start no real item of the menu bar.

    The item names have spaces, so a quote is read as the longest real path that the text after `Menu > ` starts with.
    """
    quotes, unknown = 0, []
    for path in _doc_files():
        for line in path.read_text(encoding="utf-8").splitlines():
            for match in _DOC_MENU.finditer(line):
                quotes += 1
                rest = line[match.start():]
                if any(rest.startswith(other) for other in OTHER_PROGRAMS):
                    continue
                if not any(rest.startswith(real) for real in menu if real.startswith(match.group(1) + " > ")):
                    unknown.append(f"{path.name}: {rest[:60]!r}")
    return quotes, unknown


@pytest.fixture
def real_menu(qtbot, tmp_path, monkeypatch, _no_git_state_read):
    """The menu bar of a built main window: every path the guide names has to be one of these."""
    from deletefixtures import make_layout

    from kicad_lib_manager import main_window
    from kicad_lib_manager.collection import Source

    config_base = tmp_path / "kicad_cfg"
    config_base.mkdir()
    fp_dir = tmp_path / "kicad_fp"
    fp_dir.mkdir()
    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
    monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", lambda repo_root, **kwargs: [])
    monkeypatch.setattr(main_window, "kicad_running", lambda: [])
    layout = make_layout(tmp_path / "scene")
    window = main_window.MainWindow(layout.repo_root, Source.CHOSEN)
    qtbot.addWidget(window)
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
    paths = set(menu_actions(window))
    return paths | {path.removesuffix("...") for path in paths}


def _known(path: str, menu: set[str]) -> bool:
    return path in OTHER_PROGRAMS or path in menu or path.replace("...", "") in menu or any(
        item.startswith(path + " >") for item in menu
    )


def test_every_menu_path_the_guide_names_is_an_item_of_the_real_menu_bar(real_menu):
    paths = _menu_paths_of_the_guide()
    assert len(paths) >= 25  # the scan finds the paths: a guide with no menu quote would pass anything
    wrong = [f"{where}: {path}" for where, path in paths if not _known(path, real_menu)]
    assert wrong == []


def test_every_menu_path_the_readme_claude_md_and_the_templates_name_is_an_item_of_the_real_menu_bar(real_menu):
    quotes, unknown = _unknown_menu_paths_of_the_docs(real_menu)
    assert quotes >= 60  # the scan finds the quotes: a doc with no menu quote would pass anything
    assert unknown == []


def test_the_git_menu_of_the_guide_lists_the_real_items_in_the_real_order_with_the_real_shortcuts(real_menu, qtbot):
    page = HELP_PAGES["git"]
    # the rows of the numbered table under the picture of the Git menu: the number, the item, what it does, the shortcut
    table = page[page.index('src="git-menu.pic"'):]
    table = table[:table.index("</table>")]
    rows = re.findall(r'<tr><td width="26"[^>]*>.*?</td><td width="28%"><b>(.*?)</b></td><td>.*?</td><td>(.*?)</td></tr>', table, re.S)
    named = [(plain(item), plain(shortcut)) for item, shortcut in rows]
    assert [item for item, _ in named] == [
        "Commit Changes...", "Check Remote", "Push", "Pull", "Remote...", "History...", "Git Name and Email...",
    ]
    for item, shortcut in named:
        assert f"Git > {item}" in real_menu, item
    assert dict(named)["Commit Changes..."] == "Ctrl+Shift+C"
    assert {shortcut for item, shortcut in named if item != "Commit Changes..."} == {"none"}


def test_every_name_the_story_pages_quote_in_bold_is_a_text_of_the_app(strings):
    wrong = []
    for key in STORY_PAGES:
        # The name cell of a picture's table is the control's label in the sample window (its sample part, host and count
        # included): the capture checks it against the text of the window while it draws (tests/test_guide_pictures.py)
        page = re.sub(r'<td width="28%"><b>.*?</b></td>', "", HELP_PAGES[key], flags=re.S)
        for text in _bold(page):
            if text in EMPHASIS or ARROW in text or text.endswith((".", ":")) or len(text.split()) > 9:
                continue
            for piece in re.split(r"\s+/\s+|,\s+", text):
                piece = piece.strip()
                if piece and piece not in EMPHASIS and not strings.holds(piece):
                    wrong.append(f"{key}: {piece!r}")
    assert wrong == []


def test_every_sentence_the_story_pages_quote_in_italic_is_what_the_app_says(strings):
    wrong, checked = [], 0
    for key in STORY_PAGES:
        for text in _italic(HELP_PAGES[key]):
            if len(text.split()) < 3:
                continue
            checked += 1
            if text in COMPOSED:
                assert all(strings.holds(piece) for piece in COMPOSED[text]), text
            elif not strings.holds(text.rstrip(".")) and not strings.holds(text):
                wrong.append(f"{key}: {text!r}")
    assert checked >= 25
    assert wrong == []


def test_the_scan_of_quotes_sees_a_text_the_app_does_not_have(strings):
    assert strings.holds("Nothing to commit") and strings.holds("Keep Part")
    assert not strings.holds("Press the blue button that does not exist")
