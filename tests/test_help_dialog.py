"""Help dialog content tests (plan 05-08): import flow page, Collision status, shortcuts."""

import html as html_module
import re
import types
from pathlib import Path

import pytest
import shiboken6

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSettings, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton, QDialogButtonBox, QLabel, QPushButton, QTextBrowser, QTreeWidgetItem, QWidget,
)

from zipfixtures import footprint_library_for

from kicad_lib_manager import settings
from kicad_lib_manager.importer.commit_gate import AtomicFailure, GateResult
from kicad_lib_manager.importer.commit_plan import CommitFile, CommitPlan
from kicad_lib_manager.importer.commit_step import CommitProbe
from kicad_lib_manager.importer.plan import Conflict, InstallResult
from kicad_lib_manager.widgets import import_dialog
from kicad_lib_manager.widgets.commit_panel import _ADDED_MARK, _CHANGED_MARK, CommitPanel
from kicad_lib_manager.widgets.conflict_row import ConflictRow
from kicad_lib_manager.widgets.help_dialog import HELP_PAGES, TOC_STRUCTURE, HelpDialog
from kicad_lib_manager.widgets.import_result import ImportResultView
from kicad_lib_manager.widgets.migration_dialog import (
    BROWSE_TEXT, DESTINATION_LABEL, GUESS_MARK, SUGGESTED_MARK,
)
from kicad_lib_manager.widgets import conflict_row, help_dialog, theme
from kicad_lib_manager.widgets.conflict_row import _button_qss
from kicad_lib_manager.widgets.theme import (
    ACCENT, AMBER, DISPLAY_PT, ERROR, HEADING_PT, MONO_FAMILY, MONO_PT, SURFACE_BASE,
)

# The Atomic_ install target the stub results below name
LIBRARY = "Atomic_Analog"


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    """The guide now saves the owner's place; no test here may write the real settings.ini (T-12-50)."""
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.Scope.UserScope,
        str(tmp_path / "qsettings"),
    )
    file_name = Path(settings.get_settings().fileName()).resolve()
    assert tmp_path.resolve() in file_name.parents


def _find_item(dialog: HelpDialog, key: str) -> QTreeWidgetItem:
    stack = [dialog._toc.topLevelItem(i) for i in range(dialog._toc.topLevelItemCount())]
    while stack:
        item = stack.pop()
        if item.data(0, Qt.ItemDataRole.UserRole) == key:
            return item
        stack.extend(item.child(i) for i in range(item.childCount()))
    raise AssertionError(f"no TOC item for {key}")


def test_help_import_page():
    page = HELP_PAGES["importing"]
    for text in (
        "Importing Parts", "Import Part...", "Ctrl+I", "Install Part",
        "Overwrite", "Rename", "Skip", "sym-lib-table", "fp-lib-table",
    ):
        assert text in page, text
    assert "zip" in page and "folder" in page
    assert "without changing" in page  # add-only table update
    how_to_use = next(children for key, _label, children in TOC_STRUCTURE if key == "_how_to_use")
    assert ("importing", "Importing Parts") in how_to_use
    assert how_to_use.index(("importing", "Importing Parts")) > how_to_use.index(
        ("generating", "Generating Tables")
    )


def test_help_library_tree_collision_and_amber():
    page = HELP_PAGES["library_tree"]
    assert "Collision" in page
    assert AMBER in page
    assert "#CC7700" not in page


def test_help_shortcuts_complete():
    page = HELP_PAGES["shortcuts"]
    for shortcut, action in (
        ("Ctrl+I", "Import Part"), ("Ctrl+Shift+R", "Rescan Libraries"),
        ("Ctrl+G", "Generate Tables"), ("Ctrl+R", "Restore Backup"),
        ("Ctrl+K", "Set KiCad Footprint Path"), ("Ctrl+Q", "Exit"), ("F1", "User Guide"),
        ("Ctrl+Shift+A", "Check Atomic Parts"), ("Ctrl+Shift+K", "Pin Atomic Libraries in KiCad"),
        ("Ctrl+Shift+M", "Migrate to Atomic Libraries"), ("Ctrl+Shift+L", "Library Catalog"),
        ("Ctrl+Shift+C", "Commit Changes"),
    ):
        assert shortcut in page, shortcut
        assert action in page, action
    # plan 19-06: every row names the menu the action is in, and the paragraph above the table names the menus (six
    # since Phase 22 added Git)
    assert "<th>Menu</th>" in page
    rows = {
        shortcut: menu for shortcut, menu in re.findall(
            r"<tr><td><code>([^<]+)</code></td><td>.*?</td><td>([A-Za-z]+)</td></tr>", page,
        )
    }
    assert rows == {
        "Ctrl+I": "File", "Ctrl+Q": "File",
        "Ctrl+Shift+R": "Libraries", "Ctrl+Shift+A": "Libraries", "Ctrl+Shift+M": "Libraries",
        "Ctrl+Shift+L": "Libraries", "Ctrl+Shift+C": "Git",
        "Ctrl+G": "KiCad", "Ctrl+R": "KiCad",
        "Ctrl+K": "Settings", "Ctrl+Shift+K": "Settings",
        "F1": "Help",
    }
    text = _page_text("shortcuts")
    before_table = text[:text.index("ShortcutActionMenu")]
    assert "six menus" in before_table
    for menu in ("File", "Libraries", "Git", "KiCad", "Settings", "Help"):
        assert menu in before_table, menu
    assert "<code>Ctrl+K</code></td><td>Set KiCad Footprint Path</td><td>Settings</td>" in page


def test_help_generating_page_explains_pinning():
    page = _page_text("generating")
    assert "Pin Atomic libraries in KiCad" in page
    for word in ("pins", "MPN", "Manufacturer", "Retry", "second working copy of the library"):
        assert word in page, word


def test_help_never_says_git_worktree_to_the_user():
    # one plain wording for the condition, the one the log and the dialogs use (review WR-01)
    for key in HELP_PAGES:
        assert "worktree" not in _page_text(key).lower(), key


def test_pin_section_says_it_needs_a_project():
    page = " ".join(_page_text("generating").split())
    assert "nothing is pinned and a message says why" in page
    assert "or a folder that is not one" in page


def test_pin_section_says_the_tick_unpins():
    page = _page_text("generating")
    for text in (
        "shows a tick when every Atomic_ library of the picked project is pinned in KiCad",
        "When only some are pinned there is no tick, and a click pins the rest.",
        "unpins them",
        "your own pins and the MPN and Manufacturer columns stay",
    ):
        assert text in page, text


def test_help_no_page_uses_the_old_menu_name():
    # Renamed by gap G-13-1-c; the old name must not survive on any guide page
    for key, raw in HELP_PAGES.items():
        assert "Set Up KiCad Chooser" not in raw, key
        assert "Set Up KiCad Chooser" not in _page_text(key), key


def test_help_mentions_wrong_checkout():
    """D-26: both pages say a warning names both folders when KiCad reads its libraries
    from another folder than this one (KICAD_LIB_GITHUB), and that nothing is blocked."""
    generating = _page_text("generating")
    assert "KICAD_LIB_GITHUB" in generating
    for claim in ("amber notice", "names both folders", "still written", "nothing is blocked", "Use KiCad's Folder"):
        assert claim.casefold() in generating.casefold(), claim

    importing = _page_text("importing")
    assert "KICAD_LIB_GITHUB" in importing
    for claim in ("amber line", "names both", "still written", "nothing is blocked", "Use KiCad's Folder"):
        assert claim.casefold() in importing.casefold(), claim


def test_help_wrong_checkout_no_longer_says_push_and_pull():
    for key in ("generating", "importing"):
        text = _page_text(key).casefold()
        assert "then pull" not in text, key
        assert "push them from here" not in text, key
        assert "push it from here" not in text, key


def test_help_library_tree_explains_the_atomic_marks():
    raw = HELP_PAGES["library_tree"]
    page = _page_text("library_tree")
    assert "Atomic parts" in page
    for text in (
        "Atomic_", "amber", "tooltip", "New", "Changed", "last Custom commit",
        "double-click", "Ctrl+Shift+A", "Check Atomic Parts",
        "one row for each problem", "one row for each note", "problem row",
    ):
        assert text in page, text
    assert AMBER in raw and ACCENT in raw
    assert "ki_" not in page.casefold()
    assert "#CC7700" not in raw


def _page_text(key: str) -> str:
    """A help page as the reader sees it: tags removed, entities decoded, whitespace collapsed."""
    text = html_module.unescape(re.sub(r"<[^>]+>", "", HELP_PAGES[key]))
    return re.sub(r"\s+", " ", text)


def test_help_import_start_says_the_downloads_offer_is_a_part(qtbot):
    page = _page_text("importing")
    assert (
        "The newest zip in your Downloads folder that holds a symbol and a footprint is offered, with what it holds; "
        "other zips are passed over, and the offered one is never opened by itself. Browse zip... takes any zip."
    ) in page
    assert "The newest zip in your Downloads folder is offered" not in page


def test_help_import_page_matches_finished_flow(qtbot, tmp_path):
    page = _page_text("importing")

    # every resolution button a real conflict row shows is named on the page
    row = ConflictRow(Conflict(
        key=f"footprint:{footprint_library_for(LIBRARY)}:fp", kind="footprint", name="FP",
        existing=f"{footprint_library_for(LIBRARY)}.pretty already holds a different FP.kicad_mod", suggested_name="FP_1",
    ))
    qtbot.addWidget(row)
    buttons = [b.text() for b in row.findChildren(QPushButton) if b.isCheckable()]
    assert sorted(buttons) == ["Overwrite", "Rename", "Skip"]
    for text in buttons:
        assert text in page, text

    # every section label a real Result view shows is named on the page
    view = ImportResultView()
    qtbot.addWidget(view)
    result = InstallResult(
        ok=True, library=LIBRARY, new_library=False,
        touched=(tmp_path / "Custom" / "Symbols" / f"{LIBRARY}.kicad_sym", tmp_path / "Custom" / "3DModels" / "x.stp"),
        issues=(), backup_dir=tmp_path / "bk",
    )
    view.show_result(result, types.SimpleNamespace(symbol_name="X", library=LIBRARY), tmp_path)
    shown = [w.text() for w in view.findChildren(QLabel)] + [w.text() for w in view.findChildren(QPushButton)]
    for label in ("Warnings", "Library list", "Library tables", "Files written", "Backup folder", "Open folder"):
        assert any(text.startswith(label) for text in shown), f"the view no longer shows {label!r}"
        assert label in page, label


def _section(heading: str) -> str:
    """One h3 section of the importing page as the reader sees it."""
    raw = HELP_PAGES["importing"]
    start = raw.index(f"<h3>{heading}</h3>")
    end = raw.find("<h3>", start + 1)
    text = html_module.unescape(re.sub(r"<[^>]+>", "", raw[start:end if end != -1 else len(raw)]))
    return re.sub(r"\s+", " ", text)


def test_help_names_the_cancel_button():
    section = _section("Install and result").casefold()
    for claim in ("cancel", "without installing", "greyed out", "cannot be closed or cancelled", "press cancel to stay"):
        assert claim in section, claim


def test_help_names_the_start_page_cancel():
    section = _section("Start").casefold()
    for claim in (
        "cancel", "next to", "browse zip...", "browse folder...", "without importing", "nothing is written",
        "bottom right", "install part",
    ):
        assert claim in section, claim


def test_help_says_the_window_fits_the_screen():
    section = _section("Start")
    for claim in ("opens small", "grows", "fit your screen"):
        assert claim in section, claim


def test_help_names_choose_another_package():
    label = import_dialog.CHANGE_PACKAGE_TEXT
    assert label == "Choose another package..."
    for heading in ("Start", "Install and result"):
        assert label in _section(heading), heading
    page = _page_text("importing")
    assert "CHANGE_PACKAGE_TEXT" not in page
    assert "Change..." not in page


def test_help_import_page_describes_add_model():
    page = _page_text("importing")
    assert import_dialog.ADD_MODEL_TEXT in page
    for text in (".zip", ".step", ".stp", ".wrl"):
        assert text in page, text
    items = _section("Items")
    assert "SnapEDA" in items
    assert import_dialog.ADD_MODEL_TEXT in items


def test_help_import_page_describes_rejected_model():
    items = _section("Items")
    assert import_dialog.REMOVE_MODEL_TEXT in items
    assert "red" in items
    assert "Install Part stays blocked" in items
    assert import_dialog.ADD_MODEL_TEXT in items


def test_help_import_page_failure_and_tables_claims():
    page = _page_text("importing").lower()
    for claim in (
        "every file is restored",  # a failed install
        "click install part again",
        "there is no overwrite-all",
        "reopen kicad's symbol and footprint editors",
        "no warnings",
        "is added to sym-lib-table and fp-lib-table",
        "missing from the tables shows a hint to press generate tables",
        "cannot be closed or cancelled",
        "keeps a backup of the replaced file",
    ):
        assert claim in page, claim


def test_help_describes_phase_12_behaviour():
    generating = _page_text("generating").lower()
    for claim in (
        "checks whether kicad is open", "retry", "change anyway", "not now", "only these two paths",
        "no kicad project picked", "close it in kicad first",
    ):
        assert claim in generating, claim

    importing = _page_text("importing").lower()
    for claim in (
        import_dialog.FINISHING_TEXT.lower(), "press cancel to stay",
        "points at a library that no longer exists", "added by hand", "no kicad project picked",
        "install part waits", "the kicad command-line tool is slow to respond",
    ):
        assert claim in importing, claim

    # the new sentences stay in plain words: no raw field names, program names or file names (owner preference)
    for key in ("generating", "importing"):
        text = _page_text(key).casefold()
        assert "ki_" not in text, key
        assert "kicad-cli" not in text, key
        assert "kicad_common" not in text, key


def test_refused_switch_sentence_reads_correctly():
    """IN-01: the refused-switch sentence has a space between its two source literals."""
    assert "while a scan runs, while the import window" in _page_text("library_folder")


def test_project_page_says_how_same_named_projects_read():
    """IN-03: two projects of one name show the end of their folder, more of it when the folder name is shared."""
    text = _page_text("generating")
    assert "or more of the folder" in text
    assert "show the end of their folder in brackets" in text


def test_generating_page_explains_project_lists():
    # TBL-06 (D-13.3): the first section of the page says why the lists are per project and what the report means
    sections = help_dialog.page_sections("generating")
    assert sections[0][1] == "Project library lists"
    text = _page_text("generating")
    start = text.index("Project library lists")
    section = text[start:text.index("What happens", start)].casefold()
    for claim in (
        "library lists", "shadows", "restore backup", "pcm_", "kicad_lib_github", "sym-lib-table", "fp-lib-table",
        "before it reads its global lists", "backs up", "no longer in the collection", "names each one and says why",
        "writes no row for them", "moving an old project over", ".kicad_pro", "the same name", "picking a project",
        "read from the project's own library lists", "atomic_", "a grey line", "why the folder is refused",
        "reads the ticks of the project in the box first", "never uses another project of that folder",
        "greyed out until the box holds a usable kicad project", "a line under the project box",
    ):
        assert claim in section, claim
    # the project step and the library folder page speak of the KiCad project, not the Destination box
    page = _page_text("generating").casefold()
    assert "the same name" in page[: page.index("project library lists")]
    assert "name (folder)" not in page
    assert "line under the toolbar" not in page
    assert "defaults to the repository root" not in page
    assert "stays as it is when you switch the library folder" in _page_text("library_folder")
    assert "follows the new folder" not in _page_text("library_folder")
    # the numbered steps come before the section, and the section is the page's first h3
    assert HELP_PAGES["generating"].index("<h3>Project library lists</h3>") < HELP_PAGES["generating"].index(
        "<h3>What happens</h3>"
    )


def test_user_guide_names_only_what_the_user_sees():
    # Phase 18 wording rule: the file names sym-lib-table, fp-lib-table and .kicad_pro may appear; an Issue code,
    # a Python identifier, a settings key, the lock-file name pattern and KiCad's settings file never do
    issue_code = re.compile(r"(?<![\w.-])(generate|table|fs|chooser)\.[a-z_]{3,}\b")
    identifier = re.compile(r"\b[a-z]+(?:_[a-z0-9]+)+\(")  # a call such as check_write(
    for key in ("library_folder", "generating", "importing", "migrating", "restoring"):
        text = _page_text(key).casefold()
        assert not issue_code.search(text), (key, issue_code.search(text))
        assert not identifier.search(text), (key, identifier.search(text))
        for banned in ("kicad_common", ".kicad_pro.lck", "dest_history", "check_write"):
            assert banned not in text, (key, banned)


def _panel_texts(panel) -> list[str]:
    return [w.text() for w in panel.findChildren(QLabel)] + [w.text() for w in panel.findChildren(QAbstractButton)]


def _commit_plan(tmp_path) -> CommitPlan:
    """A small CommitPlan, in the shape of make_cplan in tests/test_commit_panel.py."""
    rels = (
        (f"Symbols/{LIBRARY}.kicad_sym", "symbol"),
        (f"Footprints/{footprint_library_for(LIBRARY)}.pretty/FP_X.kicad_mod", "footprint"),
        ("3DModels/x.step", "model"),
    )
    files = tuple(
        CommitFile(rel, f"Custom/{rel}", tmp_path / "Custom" / rel, kind, "0" * 64, None) for rel, kind in rels
    )
    return CommitPlan(
        repo_root=tmp_path, custom_dir=tmp_path / "Custom", custom_rel="Custom", files=files,
        library=LIBRARY, new_library=False, symbol="PartX", footprint=f"{footprint_library_for(LIBRARY)}:FP_X", model="x.step",
        vendor="Ultra Librarian", package="x.zip", date="2026-01-02", overwrite=False, backup_dir=None,
        issues=(),
    )


def test_help_import_page_describes_commit_step(qtbot, tmp_path):
    page = _page_text("importing")

    # the labels a real panel shows, in the ready state and in the offer-to-switch state, are on the page
    panel = CommitPanel()
    qtbot.addWidget(panel)
    panel.show_plan(_commit_plan(tmp_path))
    panel.apply_probe(CommitProbe(
        state="ready", branch="main", head="abc1234def5678", parent_ok=True, parent_branch="main",
        gitlink_old="1111111aaaa", parent_dir=tmp_path,
    ))
    ready_texts = _panel_texts(panel)
    panel.apply_probe(CommitProbe(
        state="offer_switch", head="abc1234def",
        reason="Custom is not on a branch: it is on the old commit abc1234, which is part of main.",
    ))
    offer_texts = _panel_texts(panel)
    shown = ready_texts + offer_texts
    for label in ("Files to commit", "Also record this version of Custom in the parent repository", "Switch to main"):
        assert any(text.startswith(label) for text in shown), f"the panel no longer shows {label!r}"
        assert label in page, label
    assert panel.commit_button.text() == "Commit"
    assert "<b>Commit</b>" in HELP_PAGES["importing"]  # the button, named as a button
    assert "<h3>Commit</h3>" in HELP_PAGES["importing"]

    # the atomic refusal and its recovery: the page uses the words of a gated panel's buttons
    panel.apply_probe(CommitProbe(
        state="gated", reason="1 part breaks the atomic rule.", branch="main", parent_dir=tmp_path,
        gate=GateResult(blocking=(AtomicFailure(LIBRARY, f"Custom/Symbols/{LIBRARY}.kicad_sym", "P1", "mpn", "no MPN"),)),
    ))
    assert panel.state() == "gated"
    gated_buttons = [w.text() for w in panel.findChildren(QPushButton)]
    for label in ("Check again", "Open Check Atomic Parts…"):
        assert label in gated_buttons, f"the gated panel no longer shows {label!r}"
        assert label in page, label
    assert "atomic rule" in page
    assert _CHANGED_MARK in page and _ADDED_MARK in page

    # the section sits right after "Install and result" and before "Library tables"
    raw = HELP_PAGES["importing"]
    assert raw.index("<h3>Install and result</h3>") < raw.index("<h3>Commit</h3>") < raw.index("<h3>Library tables</h3>")

    lowered = page.lower()
    for claim in ("never pushed", "hooks", "not on a branch", "uncommitted", "commits wait", "push"):
        assert claim in lowered, claim

    # Commit and Switch to main keep the window open; the first check does not (IN-02)
    assert "cannot be closed" in page
    assert "while the first check runs" in page
    assert "While git runs" not in page

    # static text: no formatted vendor, user or path value (T-06-25)
    section = raw[raw.index("<h3>Commit</h3>"):raw.index("<h3>Library tables</h3>")]
    assert "{" not in section and "%s" not in section
    assert str(tmp_path) not in section and "Ultra Librarian" not in section


def test_help_commit_texts_use_plain_words():
    """The Commit section and the migration's sentence about the parent hold no Git jargon (Phase 22, section 9b)."""
    from test_plain_language import banned_in

    commit = _section("Commit")
    afterwards = _section_text("migrating", "Afterwards")
    for text in (commit, afterwards):
        assert banned_in(text) == [], text
    assert "Also record this version of Custom in the parent repository" in commit
    assert "not on a branch" in commit and "Git → Push" in commit
    assert "records this version of Custom in the parent repository" in afterwards
    for old in ("Custom ref", "detached HEAD", "origin/main"):
        assert old not in commit and old not in afterwards


def test_help_dialog_opens_importing_page(qtbot):
    dialog = HelpDialog()
    qtbot.addWidget(dialog)
    dialog._toc.setCurrentItem(_find_item(dialog, "importing"))
    assert "Importing Parts" in dialog._browser.toPlainText()
    assert "Install Part" in dialog._browser.toPlainText()


def test_help_import_page_sections_follow_the_flow():
    raw = HELP_PAGES["importing"]
    order = ["Items", "Target library", "Footprint", "Fields", "Atomic check", "Conflicts", "Install and result"]
    positions = [raw.index(f"<h3>{name}</h3>") for name in order]
    assert positions == sorted(positions)
    for name in order:
        assert raw.count(f"<h3>{name}</h3>") == 1, name


def test_help_import_page_explains_the_atomic_scheme():
    page = _page_text("importing")
    target = _section("Target library")
    for text in ("Atomic_Transistor_FET", "Atomic_", "tooltip", "similar parts", "Atomic_TI", "letter case", ".kicad_sym"):
        assert text in target, text
    assert "Atomic_Footprints" in page
    footprint = _section("Footprint")
    for text in (
        "Atomic_Footprints", import_dialog.OFFICIAL_FOOTPRINT_TEXT, import_dialog.VENDOR_FOOTPRINT_TEXT,
        "official KiCad footprint", "Not used", "never changed", "Overwrite", "Rename", "Skip", "reused",
    ):
        assert text in footprint, text
    assert "official KiCad footprint" in page
    items = _section("Items")
    assert "Not used" in items and "only the one you pick" in items


def test_help_import_page_explains_fields_and_the_install_gate():
    fields = _section("Fields")
    for text in ("Value always equals the MPN", "Texas Instruments", "Regenerate", "Keywords", "Footprint description",
                 "Footprint tags", "MPN cannot be empty", "required", "Datasheet", "Description", "Manufacturer"):
        assert text in fields, text
    assert "blank" not in fields.casefold()  # the three fields are required, never written blank
    gate = _section("Atomic check")
    for text in ("Install Part", "blocked", "MPN", "Manufacturer", "Datasheet", "Description", "3D model", "Click a problem",
                 import_dialog.ADD_MODEL_TEXT, "official KiCad footprint"):
        assert text in gate, text


def test_help_import_page_uses_plain_words():
    raw = HELP_PAGES["importing"]
    page = _page_text("importing")
    for banned in ("SubCategory", "Make linked", "ki_", "install.atomic", "<Type>"):
        assert banned not in page, banned
    assert "ki_" not in raw
    # the old generic-word rule is gone: no sentence about name parts
    assert "generic words" not in page


# -- Task 3: the "Migrating to Atomic Libraries" page and its shortcut (D-13, D-15, D-16, D-17) --


def test_help_migrating_page():
    raw = HELP_PAGES["migrating"]
    # The page's body starts with its <h2>, same convention as every other HELP_PAGES entry
    assert "<body><h2>Migrating to Atomic Libraries</h2>" in raw
    for heading in ("Before you start", "The preview", "Run and result", "Afterwards"):
        assert f"<h3>{heading}</h3>" in raw, heading

    page = _page_text("migrating")
    for text in (
        "Ctrl+Shift+M", "uncommitted files", "pre-atomic", "failure strip", "Run Migration",
        "Files", "leftover files", "Generate Tables", "Pin Atomic Libraries in KiCad",
        "MIGRATION-ATOMIC.md", "Edit Symbol Library Links", "Update Symbols from Library",
        "Update PCB from Schematic", DESTINATION_LABEL, BROWSE_TEXT, "KiCad project",
    ):
        assert text in page, text
    assert DESTINATION_LABEL == "Library lists go to:"
    assert "the Destination box of the main window" not in page
    assert "ki_" not in page
    assert "ki_" not in raw
    # A guessed library is marked and blocks Run until confirmed; a confident one is only marked
    for text in (GUESS_MARK, SUGGESTED_MARK):
        assert text in page, text
    assert "failure strip" in page
    assert "only on the first letters" in page


def test_help_importing_page_says_when_similar_parts_decide():
    page = _page_text("importing")
    assert "only the first letters match" in page
    assert "description decides" in page


def test_help_css_uses_theme_tokens_only():
    css = help_dialog.CSS
    colours = {v.upper() for k, v in vars(theme).items() if k.isupper() and isinstance(v, str) and v.startswith("#")}
    found = re.findall(r"#[0-9A-Fa-f]{3,8}\b", css)
    assert found, "the stylesheet no longer carries any colour"
    for literal in found:
        assert literal.upper() in colours, literal
    assert re.search(r"font-size:\s*\d+px", css) is None
    for text in (f"{DISPLAY_PT}pt", f"{HEADING_PT}pt", f"{MONO_PT}pt", MONO_FAMILY):
        assert text in css, text
    assert "border-radius" not in css
    # the source holds no colour literal either: the stylesheet is built from the constants
    source = Path(help_dialog.__file__).read_text(encoding="utf-8")
    assert re.findall(r"#[0-9A-Fa-f]{3,8}\b", source) == []


@pytest.mark.parametrize("rendered", [False, True], ids=["raw_page", "rendered_page"])
def test_help_headings_keep_their_sizes(qtbot, rendered):
    browser = QTextBrowser()
    qtbot.addWidget(browser)
    browser.setHtml(help_dialog.render_page("importing") if rendered else HELP_PAGES["importing"])

    def first_size(level: int) -> float:
        block = browser.document().firstBlock()
        while block.isValid():
            if block.blockFormat().headingLevel() == level:
                return next(iter(block)).fragment().charFormat().fontPointSize()
            block = block.next()
        raise AssertionError(f"no level {level} heading on the page")

    assert first_size(2) == DISPLAY_PT
    assert first_size(3) == HEADING_PT
    mono = set()
    block = browser.document().firstBlock()
    while block.isValid():
        for fragment in block:
            fmt = fragment.fragment().charFormat()
            if MONO_FAMILY in fmt.fontFamilies():
                mono.add(fmt.fontPointSize())
        block = block.next()
    assert mono, "no code or pre text on the page"
    assert mono == {float(MONO_PT)}


def test_conflict_row_styles_use_theme_tokens():
    text = Path(conflict_row.__file__).read_text(encoding="utf-8")
    assert re.findall(r"#[0-9A-Fa-f]{3,8}\b", text) == []
    qss = _button_qss(ERROR)
    assert f"background-color: {SURFACE_BASE}" in qss
    assert f"color: {SURFACE_BASE}" in qss
    assert re.fullmatch(r"#FFFFFF", theme.SURFACE_BASE)


def test_help_dialog_opens_on_a_given_topic(qtbot):
    dialog = HelpDialog(topic="importing")
    qtbot.addWidget(dialog)
    assert dialog._toc.currentItem().data(0, Qt.ItemDataRole.UserRole) == "importing"
    assert "Importing Parts" in dialog._browser.toPlainText()

    # no topic and nothing saved: Overview, the first topic
    default = HelpDialog()
    qtbot.addWidget(default)
    assert default._toc.currentItem() is default._toc.topLevelItem(0)
    assert default._toc.currentItem().data(0, Qt.ItemDataRole.UserRole) == "overview"
    assert "Overview" in default._browser.toPlainText()

    # an unknown key raises nothing and opens on Overview
    unknown = HelpDialog(topic="no_such_page")
    qtbot.addWidget(unknown)
    assert unknown._toc.currentItem().data(0, Qt.ItemDataRole.UserRole) == "overview"

    # an open dialog moves to another topic, or stays put when the key is unknown
    assert dialog.show_topic("shortcuts") is True
    assert dialog._toc.currentItem().data(0, Qt.ItemDataRole.UserRole) == "shortcuts"
    assert "Keyboard Shortcuts" in dialog._browser.toPlainText()
    before = dialog._toc.currentItem()
    assert dialog.show_topic("no_such_page") is False
    assert dialog._toc.currentItem() is before

    # a page key still selects the page item, and a section key opens its page at that heading (plan 12-14)
    assert dialog.show_topic("importing") is True
    assert dialog._toc.currentItem().data(0, Qt.ItemDataRole.UserRole) == "importing"
    sectioned = HelpDialog(topic="importing#conflicts")
    qtbot.addWidget(sectioned)
    assert sectioned._toc.currentItem().data(0, Qt.ItemDataRole.UserRole) == "importing#conflicts"
    assert _headings(sectioned._browser, 2)[0][1] == "4.4 Importing Parts"
    sectioned.show()
    qtbot.waitExposed(sectioned)
    qtbot.waitUntil(lambda: _heading_is_in_view(sectioned._browser, "4.4.7 Conflicts"), timeout=30000)
    assert sectioned._browser.verticalScrollBar().value() > 0


def test_help_names_the_toolbar_help():
    start = _section("Start")
    for text in (
        "toolbar", import_dialog.HELP_ACTION_TEXT, "F1", "every step", "stays open",
        "its own window", "beside the main window", "when the import window closes",
    ):
        assert text in start, text
    shortcuts = _page_text("shortcuts")
    for text in ("F1", "User Guide", "import window", "Importing Parts", "toolbar", "its own window"):
        assert text in shortcuts, text
    for key in ("importing", "shortcuts"):
        assert "HELP_ACTION_TEXT" not in _page_text(key)
        assert "HELP_ACTION_TEXT" not in HELP_PAGES[key]


# -- The Library Catalog page (phase 17, plan 17-16; CAT-01, CAT-10) ---------------------------------------------

CATALOG_SECTIONS = [
    "What the catalog is", "Adding a library", "Adding by web address", "Libraries from KiCad's add-on list",
    "If a library cannot be added yet", "Licences", "Updating", "Removing", "If a library shows a problem",
    "Update checks", "Path variables",
]


def _catalog_section(label: str) -> str:
    """One h3 section of the catalog page as the reader sees it."""
    raw = HELP_PAGES["catalog"]
    start = raw.index(f"<h3>{label}</h3>")
    nxt = raw.find("<h3>", start + 1)
    body = raw[start:nxt if nxt != -1 else len(raw)]
    return re.sub(r"\s+", " ", html_module.unescape(re.sub(r"<[^>]+>", "", body)))


def test_catalog_page_sections():
    raw = HELP_PAGES["catalog"]
    assert raw.count("<h2>") == 1 and "<h2>Library Catalog</h2>" in raw
    assert help_dialog.page_sections("catalog") == [(help_dialog.section_anchor(s), s) for s in CATALOG_SECTIONS]


def test_catalog_page_is_after_importing():
    how_to_use = next(children for key, _label, children in TOC_STRUCTURE if key == "_how_to_use")
    assert ("catalog", "Library Catalog") in how_to_use
    assert how_to_use.index(("catalog", "Library Catalog")) == how_to_use.index(("importing", "Importing Parts")) + 1
    assert how_to_use.index(("catalog", "Library Catalog")) < how_to_use.index(("migrating", "Migrating to Atomic Libraries"))


def test_catalog_topic_is_a_guide_page():
    from kicad_lib_manager.widgets.catalog_dialog import CATALOG_TOPIC

    assert CATALOG_TOPIC in HELP_PAGES


def test_catalog_page_opens_from_the_catalog_topic(qtbot):
    dialog = HelpDialog(topic="catalog")
    qtbot.addWidget(dialog)
    assert _current_key(dialog) == "catalog"
    assert dialog.shows_asked_topic()  # a topic a caller asked for is not the owner's remembered place
    assert settings.load_help_topic() != "catalog"


def test_catalog_page_names_the_window_and_the_buttons():
    page = _page_text("catalog")
    assert "Libraries → Library Catalog..." in page
    for text in (
        "Libraries", "Library Catalog...", "Ctrl+Shift+L", "(2 updates)", "Search libraries", "Check for Updates",
        "Add This Library", "Download and Check", "Cancel Adding", "Add Library", "Discard Download",
        "Add by URL...", "Check Repository", "Update This Library", "Update Library", "Keep Current Version",
        "Cancel Updating", "Remove This Library", "Remove Library", "Keep Library", "Reinstall This Library",
        "Set Path Variables...", "Generate Tables", "I have read the licence terms",
    ):
        assert text in page, text


def test_catalog_page_says_where_kicads_list_installs():
    """D-45 (plan 17-37): KiCad's list installs the KiCad way, where KiCad's manager sees it; the rest stays KiCad's."""
    intro = _catalog_section("What the catalog is")
    for claim in (
        "ThirdParty", "catalog.json", "does not commit",
        "KiCad's add-on folder", "KiCad's list of installed add-ons", "Plugin and Content Manager",
        "plugins", "colour themes",
    ):
        assert claim in intro, claim
    assert "never touches" not in intro  # the D-33 claim is superseded: the app now writes KiCad's record
    assert "installed_packages.json" not in _page_text("catalog")  # plain words, no file name of KiCad's
    assert "Git 2.32" in intro  # the version the catalog needs for its downloads
    assert "3D model" in intro and "warning" in intro  # a missing upstream model is a warning, not a problem


def test_catalog_page_says_the_final_write_cannot_be_stopped():
    adding = _catalog_section("Adding a library")
    for claim in ("Nothing is written to your collection", "cannot be stopped", "same name", "never changed", "unticked"):
        assert claim in adding, claim
    assert "Cancel Adding" in adding and "deleted" in adding
    assert "WurthElektronik/KiCad-Library" in adding and "ThirdParty/WurthElektronik" in adding  # the ticks carry over


def test_catalog_page_removing_defaults_to_keeping_the_library():
    removing = _catalog_section("Removing")
    for claim in ("Keep Library", "Esc", "Remove Library", "cannot be stopped", "Generate Tables", "stay set"):
        assert claim in removing, claim


def test_catalog_page_update_refuses_changed_files():
    updating = _catalog_section("Updating")
    for claim in ("Looking for changes", "Libraries added", "Libraries removed", "Custom", "overwrite", "Keep Current Version"):
        assert claim in updating, claim


def test_catalog_page_licences_never_refuse():
    licences = _catalog_section("Licences")
    for claim in ("nothing is refused", "I have read the licence terms", "share-alike", "proprietary", "keeps its own licence"):
        assert claim.casefold() in licences.casefold(), claim


def test_catalog_page_update_checks_write_nothing_and_stay_silent_offline():
    checks = _catalog_section("Update checks")
    for claim in ("at every start", "downloads nothing", "writes no file", "no message", "Check for Updates"):
        assert claim in checks, claim


def test_catalog_page_problems_and_path_variables():
    problems = _catalog_section("If a library shows a problem")
    for claim in (
        "Problem: folder missing", "Reinstall This Library", "Problem: not in the catalog", "never deletes",
        "Problem: second copy", "Remove This Library", "its own row",
    ):
        assert claim in problems, claim
    variables = _catalog_section("Path variables")
    for claim in (
        "Change KiCad path variables?", "Keep Current Variables", "Set Path Variables...", "restart KiCad",
        "Settings → KiCad Path Variables...", "Change Variables",
    ):
        assert claim.casefold() in variables.casefold(), claim
    assert "No is the default" not in variables
    # D-39: KiCad finds the 3D models of its add-ons itself
    assert "KiCad's add-on list need no path variable" in variables
    by_url = _catalog_section("Adding by web address")
    assert "on KiCad's add-on list" in by_url and "points you to its row" in by_url  # D-44: no second copy by URL


def test_catalog_page_plain_language():
    page = _page_text("catalog")
    for word in ("ls-remote", "clone", "SPDX", "manifest", "submodule", "refspec", "--depth", "LFS", "staging"):
        assert word.casefold() not in page.casefold(), word
    # the abbreviation of KiCad's add-on manager is never used; PCM_ appears only inside a library name
    assert not re.search(r"PCM(?!_)", page)
    # the file name catalog.json is the one name from the record the page may use; no field names of it
    for field in ('"id"', "legacy_prefix", "licence_spdx", "acknowledged", "vars"):
        assert field not in page, field
    assert not re.search(r"(?<![A-Za-z])[A-Za-z]:[\\/]", page)  # no folder of anybody's computer


def test_catalog_page_names_kicads_list():
    intro = _catalog_section("What the catalog is")
    for claim in (
        "KiCad's add-on list", "reviewed by the KiCad team", "Reading KiCad's add-on list...", "Listed in",
        "Showing KiCad's add-on list from", "only the app's own list", "nothing is logged",
    ):
        assert claim in intro, claim
    assert "size on disk" in intro.casefold()  # the Size column of an installed library


def test_catalog_page_explains_cannot_be_added_yet():
    """D-47 (plan 17-37): the reasons are KiCad's version rules; the D-33 program, other-site and packed-file
    reasons are gone."""
    section = _catalog_section("If a library cannot be added yet")
    for claim in (
        "Cannot be added yet", "no Add This Library",
        "no version", "newer KiCad", "check value", "KiCad's settings were not found",
    ):
        assert claim in section, claim
    for old in ("part of the repository of a program", "another site than GitHub", "packed file"):
        assert old not in section, old


def test_catalog_page_explains_the_names():
    adding = _catalog_section("Adding a library")
    for claim in ("from KiCad's add-on list", "Names in KiCad", "the next time it starts"):
        assert claim in adding, claim
    assert "footprint files" in adding  # the check counts them while it runs
    by_url = _catalog_section("Adding by web address")  # the PCM_ rule (D-34) now applies to these only
    for claim in ("PCM_Espressif", "their own names", "KiCad's own entry"):
        assert claim in by_url, claim


def test_catalog_page_explains_kicads_way():
    """D-38 to D-43, D-46, D-47, D-49 (plan 17-37): the libraries of KiCad's list, the KiCad way."""
    section = _catalog_section("Libraries from KiCad's add-on list")
    for claim in (
        "KiCad's add-on folder", "KiCad's list of installed add-ons", "the next time it starts", "Close KiCad first",
        "Pinned in KiCad", "Installed in KiCad", "testing version", "Names in KiCad", "both",
        "newest KiCad", "backup",
    ):
        assert claim in section, claim
    # a user who stops using the app carries on with KiCad's own manager
    assert "carry on with KiCad's Plugin and Content Manager" in section
    for word in ("never touches", "installed_packages", "3rdparty"):
        assert word not in section, word


def test_main_window_page_names_the_add_ons_group():
    """D-41 (plan 17-31): the read-only KiCad add-ons group of both trees."""
    page = _page_text("library_tree")
    for claim in ("KiCad add-ons", "no tick box", "Generate Tables"):
        assert claim in page, claim


def test_catalog_page_mentions_the_refresh_and_the_log():
    adding = _catalog_section("Adding a library")
    for claim in ("Refreshing the library list after", "main window", "one line for each library"):
        assert claim in adding, claim
    for claim in ("3D model", "footprint"):
        assert claim in adding, claim
    removing = _catalog_section("Removing")
    assert "symbol libraries and" in removing and "footprint libraries" in removing and "apart" in removing


def test_guide_mentions_the_scratch_switch():
    page = _page_text("library_folder")
    for claim in ("--scratch-root", "settings", "backups", "KiCad's settings", "first line", "trial"):
        assert claim in page, claim
    assert "KICAD_LIBMGR_SCRATCH_ROOT" in page


def test_help_library_tree_names_catalog_sources():
    page = _page_text("library_tree")
    assert "each catalog library" in page and "WurthElektronik" in page


# -- Numbered menu with the pages' sections (plan 12-14, G-12-11) ---------------------------------------------

MENU_NUMBERS = {
    "overview": "1", "_getting_started": "2", "installing": "2.1", "requirements": "2.2", "how_to_run": "2.3",
    "_on_launch": "3", "library_folder": "3.1", "kicad_detection": "3.2", "repo_scan": "3.3",
    "_how_to_use": "4", "library_tree": "4.1", "selecting": "4.2", "generating": "4.3", "importing": "4.4",
    "catalog": "4.5", "git": "4.6", "migrating": "4.7", "restoring": "4.8", "filter": "5", "shortcuts": "6",
    "roadmap": "7",
}
IMPORTING_SECTIONS = [
    "Start", "Items", "Target library", "Footprint", "Fields", "Atomic check", "Conflicts",
    "Replacing a part that is already installed", "Install and result", "Commit", "Library tables",
]


def _headings(browser: QTextBrowser, level: int) -> list[tuple]:
    """(block, text) of every heading block of this level on the shown page, in page order."""
    found = []
    block = browser.document().firstBlock()
    while block.isValid():
        if block.blockFormat().headingLevel() == level:
            found.append((block, block.text()))
        block = block.next()
    return found


def _heading_is_in_view(browser: QTextBrowser, text: str) -> bool:
    for block, shown in _headings(browser, 3):
        if shown == text:
            top = browser.document().documentLayout().blockBoundingRect(block).top() - browser.verticalScrollBar().value()
            return -1 < top < browser.viewport().height()  # the scroll value is whole pixels, the heading top is not
    return False


def _page_items(dialog: HelpDialog) -> list[QTreeWidgetItem]:
    """Every menu item that shows a whole page, in menu order."""
    items, stack = [], [dialog._toc.topLevelItem(i) for i in range(dialog._toc.topLevelItemCount())]
    while stack:
        item = stack.pop(0)
        if item.data(0, Qt.ItemDataRole.UserRole) in HELP_PAGES:
            items.append(item)
        for i in range(item.childCount()):
            if "#" not in item.child(i).data(0, Qt.ItemDataRole.UserRole):
                stack.append(item.child(i))
    return items


def _click_row(dialog: HelpDialog, item: QTreeWidgetItem) -> None:
    toc = dialog._toc
    toc.scrollToItem(item)
    QTest.mouseClick(toc.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, toc.visualItemRect(item).center())


def _current_key(dialog: HelpDialog) -> str:
    return dialog._toc.currentItem().data(0, Qt.ItemDataRole.UserRole)


def test_section_anchor_keeps_only_letters_digits_and_single_hyphens():
    assert help_dialog.section_anchor("Install and result") == "install-and-result"
    assert help_dialog.section_anchor("  Per-source scoping! ") == "per-source-scoping"
    assert help_dialog.section_anchor("Atomic  check") == "atomic-check"
    assert help_dialog.page_sections("filter") == [("how-it-works", "How it works"), ("per-source-scoping", "Per-source scoping")]


def test_help_outline_numbers_follow_the_menu_order():
    outline = help_dialog.help_outline()
    numbers = {entry.key: entry.number for entry in outline}
    assert {key: numbers[key] for key in MENU_NUMBERS} == MENU_NUMBERS
    importing = [entry for entry in outline if entry.parent == "importing"]
    assert [entry.text for entry in importing] == [f"4.4.{i} {name}" for i, name in enumerate(IMPORTING_SECTIONS, 1)]
    assert numbers["importing#conflicts"] == "4.4.7"
    assert [entry.text for entry in outline if entry.parent == "filter"] == ["5.1 How it works", "5.2 Per-source scoping"]
    assert sum(1 for entry in outline if entry.anchor is not None) == (
        29 + len(CATALOG_SECTIONS) + len(help_dialog.page_sections("library_folder"))
        + len(help_dialog.page_sections("installing")) + len(help_dialog.page_sections("git"))
    )
    first = outline[0]
    assert (first.key, first.text, first.parent, first.page, first.anchor) == ("overview", "1 Overview", None, "overview", None)
    group = next(entry for entry in outline if entry.key == "_how_to_use")
    assert group.text == "4 How to Use" and group.page is None


def test_every_page_heading_is_in_the_menu_under_its_page(qtbot):
    dialog = HelpDialog()
    qtbot.addWidget(dialog)
    outline_keys = [entry.key for entry in help_dialog.help_outline()]
    for key, raw in HELP_PAGES.items():
        assert outline_keys.count(key) == 1, key
        item = _find_item(dialog, key)
        number = item.text(0).split(" ", 1)[0]
        labels = re.findall(r"<h3>(.*?)</h3>", raw, re.S)
        assert raw.count("<h3") == len(labels), f"{key} has an h3 that is not a bare <h3> tag"
        assert [item.child(i).text(0) for i in range(item.childCount())] == [
            f"{number}.{n} {html_module.unescape(label)}" for n, label in enumerate(labels, 1)
        ]
        anchors = []
        for i in range(item.childCount()):
            page_key, _, anchor = item.child(i).data(0, Qt.ItemDataRole.UserRole).partition("#")
            assert page_key == key
            assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", anchor), anchor
            anchors.append(anchor)
        assert len(set(anchors)) == len(anchors), key


def test_page_headings_carry_the_menu_numbers(qtbot):
    dialog = HelpDialog()
    qtbot.addWidget(dialog)
    for item in _page_items(dialog):
        dialog._toc.setCurrentItem(item)
        assert _headings(dialog._browser, 2)[0][1] == item.text(0)
        assert [text for _block, text in _headings(dialog._browser, 3)] == [item.child(i).text(0) for i in range(item.childCount())]


def test_clicking_a_section_scrolls_to_its_heading(qtbot):
    dialog = HelpDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    browser = dialog._browser
    for page in _page_items(dialog):
        for i in range(page.childCount()):
            section = page.child(i)
            dialog._toc.setCurrentItem(section)
            assert _headings(browser, 2)[0][1] == page.text(0)
            qtbot.waitUntil(lambda: _heading_is_in_view(browser, section.text(0)), timeout=30000)
    dialog.show_topic("importing#conflicts")
    qtbot.waitUntil(lambda: browser.verticalScrollBar().value() > 0, timeout=30000)
    assert _heading_is_in_view(browser, "4.4.7 Conflicts")

    _click_row(dialog, _find_item(dialog, "importing#commit"))
    qtbot.waitUntil(lambda: _current_key(dialog) == "importing#commit", timeout=30000)
    qtbot.waitUntil(lambda: _heading_is_in_view(browser, "4.4.10 Commit"), timeout=30000)


def test_menu_expands_the_shown_page_only(qtbot):
    dialog = HelpDialog(topic="importing")
    qtbot.addWidget(dialog)
    paged = ("importing", "generating", "library_tree", "kicad_detection", "filter")
    groups = ("_getting_started", "_on_launch", "_how_to_use")

    def expanded() -> dict[str, bool]:
        return {key: _find_item(dialog, key).isExpanded() for key in paged}

    assert expanded() == {"importing": True, "generating": False, "library_tree": False, "kicad_detection": False, "filter": False}
    assert all(_find_item(dialog, key).isExpanded() for key in groups)

    assert dialog.show_topic("generating") is True
    assert expanded() == {"importing": False, "generating": True, "library_tree": False, "kicad_detection": False, "filter": False}
    assert dialog.show_topic("filter#how-it-works") is True
    assert expanded() == {"importing": False, "generating": False, "library_tree": False, "kicad_detection": False, "filter": True}
    assert all(_find_item(dialog, key).isExpanded() for key in groups)


def test_clicking_a_page_below_the_open_one_selects_it(qtbot):
    # The click folds the open page's sections, which moves the rows under the mouse; the new page stays selected
    dialog = HelpDialog(topic="importing")
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    _click_row(dialog, _find_item(dialog, "shortcuts"))
    qtbot.waitUntil(lambda: not _find_item(dialog, "importing").isExpanded(), timeout=30000)
    assert _current_key(dialog) == "shortcuts"
    assert "Keyboard Shortcuts" in dialog._browser.toPlainText()


def test_clicking_the_selected_section_again_scrolls_back(qtbot):
    dialog = HelpDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    browser = dialog._browser
    dialog.show_topic("importing#conflicts")
    qtbot.waitUntil(lambda: _heading_is_in_view(browser, "4.4.7 Conflicts"), timeout=30000)

    browser.verticalScrollBar().setValue(0)
    assert not _heading_is_in_view(browser, "4.4.7 Conflicts")
    _click_row(dialog, _find_item(dialog, "importing#conflicts"))
    assert _current_key(dialog) == "importing#conflicts"
    qtbot.waitUntil(lambda: _heading_is_in_view(browser, "4.4.7 Conflicts"), timeout=30000)


def test_help_dialog_fits_the_screen(qtbot, monkeypatch):
    area = QRect(0, 0, 960, 492)  # Full HD at 200%
    monkeypatch.setattr(import_dialog, "screen_area", lambda widget: area)
    dialog = HelpDialog()  # the way the main window opens it, with no parent
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    assert area.contains(dialog.frameGeometry())
    assert dialog.height() <= 452


def test_numbers_are_rendered_not_typed():
    for key, page in HELP_PAGES.items():
        assert re.search(r"<h[23]>\s*\d", page) is None, key
    for _key, label, children in TOC_STRUCTURE:
        assert not label[:1].isdigit()
        assert not any(child_label[:1].isdigit() for _child_key, child_label in children)
    rendered = help_dialog.render_page("importing")
    assert "<h2>4.4 Importing Parts</h2>" in rendered
    assert '<h3><a name="conflicts"></a>4.4.7 Conflicts</h3>' in rendered
    assert "<h3>Conflicts</h3>" in HELP_PAGES["importing"]
    assert help_dialog.render_page("importing") == rendered


def _heading_looks(browser: QTextBrowser, level: int) -> list[set[tuple]]:
    """For each heading block of this level, the (point size, foreground) of every fragment in it."""
    looks = []
    for block, _text in _headings(browser, level):
        looks.append({
            (fmt.fontPointSize(), fmt.foreground().style(), fmt.foreground().color().name().upper())
            for fmt in (fragment.fragment().charFormat() for fragment in block)
        })
    return looks


@pytest.mark.parametrize("key", ["importing", "filter"])
def test_rendered_headings_keep_their_look(qtbot, key):
    raw, rendered = QTextBrowser(), QTextBrowser()
    for browser in (raw, rendered):
        qtbot.addWidget(browser)
    raw.setHtml(HELP_PAGES[key])
    rendered.setHtml(help_dialog.render_page(key))
    for level in (2, 3):
        assert _heading_looks(raw, level), f"no level {level} heading on the {key} page"
        assert _heading_looks(rendered, level) == _heading_looks(raw, level)
    # an anchor that took the link style would show the accent colour in a section heading
    for look in _heading_looks(rendered, 3):
        assert all(colour != ACCENT.upper() for _size, _style, colour in look)


def test_help_repo_scan_explains_skip_and_the_saved_scan():
    page = _page_text("repo_scan")

    for text in (
        "saved scan", "no library file changed", "Rescan", "Loading Libraries", "Skip",
        "3D model paths", "still listed", "Generate Tables", "symbols are read",
    ):
        assert text in page, text
    assert "<h3" not in HELP_PAGES["repo_scan"]


# -- The guide remembers the owner's place (plan 12-19, G-12-23) ------------------------------------------------


def _expanded_page_keys(dialog: HelpDialog) -> set[str]:
    """The keys of the page items that show their sections."""
    return {
        item.data(0, Qt.ItemDataRole.UserRole)
        for item in _page_items(dialog)
        if item.childCount() > 0 and item.isExpanded()
    }


def test_help_topic_settings_round_trip():
    assert settings.load_help_topic() is None
    settings.save_help_topic("importing#conflicts")
    assert settings.load_help_topic() == "importing#conflicts"
    # the stored value is untrusted: anything but a non-empty text reads as nothing saved
    for odd in ("", 7, ["a"]):
        settings.get_settings().setValue("help/last_topic", odd)
        assert settings.load_help_topic() is None, odd


@pytest.mark.parametrize("how", ["close", "escape", "parent deleted"])
def test_owner_choice_is_remembered_after_close_escape_and_parent_deleted(qtbot, how):
    parent = QWidget() if how == "parent deleted" else None
    dialog = HelpDialog(parent)
    if parent is None:
        qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)

    _click_row(dialog, _find_item(dialog, "importing#conflicts"))
    qtbot.waitUntil(lambda: _current_key(dialog) == "importing#conflicts", timeout=30000)

    if how == "close":
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Close).click()
        qtbot.waitUntil(lambda: not dialog.isVisible(), timeout=30000)
        assert not dialog.isVisible()
    elif how == "escape":
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
        qtbot.waitUntil(lambda: not dialog.isVisible(), timeout=30000)
        assert not dialog.isVisible()
    else:
        shiboken6.delete(parent)
        assert not shiboken6.isValid(dialog)

    reopened = HelpDialog()
    qtbot.addWidget(reopened)
    reopened.show()
    qtbot.waitExposed(reopened)
    assert _current_key(reopened) == "importing#conflicts"
    assert reopened._toc.currentItem().isSelected()
    # the node's page is open, every other page with sections is folded
    assert _expanded_page_keys(reopened) == {"importing"}
    qtbot.waitUntil(lambda: _heading_is_in_view(reopened._browser, "4.4.7 Conflicts"), timeout=30000)


def test_saved_place_survives_a_restart(qtbot):
    settings.save_help_topic("filter#per-source-scoping")
    dialog = HelpDialog()
    qtbot.addWidget(dialog)
    assert _current_key(dialog) == "filter#per-source-scoping"
    assert _expanded_page_keys(dialog) == {"filter"}
    assert "5 Footprint Filter" in dialog._browser.toPlainText()
    dialog.show()
    qtbot.waitExposed(dialog)
    qtbot.waitUntil(lambda: _heading_is_in_view(dialog._browser, "5.2 Per-source scoping"), timeout=30000)


def test_an_explicit_topic_wins_and_is_not_remembered(qtbot):
    settings.save_help_topic("filter")
    dialog = HelpDialog(topic="importing")
    qtbot.addWidget(dialog)
    assert _current_key(dialog) == "importing"
    assert settings.load_help_topic() == "filter"

    # a program-driven move on an open guide is not the owner's either
    assert dialog.show_topic("shortcuts") is True
    assert _current_key(dialog) == "shortcuts"
    assert settings.load_help_topic() == "filter"

    later = HelpDialog()
    qtbot.addWidget(later)
    assert _current_key(later) == "filter"
    assert settings.load_help_topic() == "filter"

    # the owner's own click is remembered
    dialog.show()
    qtbot.waitExposed(dialog)
    _click_row(dialog, _find_item(dialog, "generating"))
    qtbot.waitUntil(lambda: _current_key(dialog) == "generating", timeout=30000)
    assert settings.load_help_topic() == "generating"


@pytest.mark.parametrize("saved, opens", [
    ("importing#no-such-heading", "importing"),
    ("no_such_page", "overview"),
    ("_how_to_use", "library_tree"),  # a group opens its first page
    ("", "overview"),  # empty reads as nothing saved
])
def test_stale_saved_places_fall_back(qtbot, saved, opens):
    settings.get_settings().setValue("help/last_topic", saved)
    dialog = HelpDialog()
    qtbot.addWidget(dialog)
    assert _current_key(dialog) == opens
    # the fallback itself is not an owner move: the odd value stays as it was
    assert settings.get_settings().value("help/last_topic", "") == saved
    assert dialog._browser.toPlainText().strip() != ""


# -- The guide brings the chosen heading back (plan 12-21, G-12-27) --------------------------------------------


def _heading_near_top(browser: QTextBrowser, text: str) -> bool:
    """True when the level-3 heading is scrolled to, near the top of the view, not merely on screen."""
    for block, shown in _headings(browser, 3):
        if shown == text:
            top = browser.document().documentLayout().blockBoundingRect(block).top() - browser.verticalScrollBar().value()
            return -1 < top < browser.viewport().height() / 4
    return False


def _selected_keys(dialog: HelpDialog) -> list[str]:
    return [item.data(0, Qt.ItemDataRole.UserRole) for item in dialog._toc.selectedItems()]


def test_asked_topic_lasts_until_the_owner_moves(qtbot):
    dialog = HelpDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    assert dialog.shows_asked_topic() is False

    assert dialog.show_topic("importing") is True
    assert dialog.shows_asked_topic() is True
    dialog.show_remembered()
    assert dialog.shows_asked_topic() is False

    assert dialog.show_topic("importing") is True
    _click_row(dialog, _find_item(dialog, "generating"))
    qtbot.waitUntil(lambda: _current_key(dialog) == "generating", timeout=30000)
    assert dialog.shows_asked_topic() is False
    assert settings.load_help_topic() == "generating"

    dialog.show_remembered()
    assert dialog.show_topic("no_such_page") is False
    assert dialog.shows_asked_topic() is False


@pytest.mark.parametrize("how", ["close", "escape"])
def test_reopened_guide_brings_the_section_heading_back(qtbot, how):
    dialog = HelpDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    _click_row(dialog, _find_item(dialog, "importing#conflicts"))
    qtbot.waitUntil(lambda: _current_key(dialog) == "importing#conflicts", timeout=30000)
    qtbot.waitUntil(lambda: _heading_near_top(dialog._browser, "4.4.7 Conflicts"), timeout=30000)

    dialog._browser.verticalScrollBar().setValue(0)
    assert not _heading_is_in_view(dialog._browser, "4.4.7 Conflicts")

    if how == "close":
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Close).click()
    else:
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
    qtbot.waitUntil(lambda: not dialog.isVisible(), timeout=30000)
    assert not dialog.isVisible()

    # what MainWindow.show_guide does with a hidden guide
    dialog.show_remembered()
    dialog.show()
    qtbot.waitExposed(dialog)
    assert _current_key(dialog) == "importing#conflicts"
    assert _selected_keys(dialog) == ["importing#conflicts"]  # a pin: the page row is not the selected one
    assert _expanded_page_keys(dialog) == {"importing"}
    assert settings.load_help_topic() == "importing#conflicts"
    qtbot.waitUntil(lambda: _heading_near_top(dialog._browser, "4.4.7 Conflicts"), timeout=30000)


def test_show_topic_on_the_shown_topic_brings_its_heading_back(qtbot):
    dialog = HelpDialog(topic="importing#conflicts")
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    qtbot.waitUntil(lambda: _heading_near_top(dialog._browser, "4.4.7 Conflicts"), timeout=30000)

    dialog._browser.verticalScrollBar().setValue(0)
    assert dialog.show_topic("importing#conflicts") is True
    qtbot.waitUntil(lambda: _heading_near_top(dialog._browser, "4.4.7 Conflicts"), timeout=30000)

    assert dialog.show_topic("importing") is True
    bar = dialog._browser.verticalScrollBar()
    bar.setValue(bar.maximum())
    assert bar.value() > 0
    assert dialog.show_topic("importing") is True
    qtbot.waitUntil(lambda: bar.value() == 0, timeout=30000)

    assert settings.load_help_topic() is None  # programmatic moves save nothing


def test_fresh_guide_shows_the_saved_heading_after_fit_window_narrows(qtbot, monkeypatch):
    # 860 px plus the frame no longer fits, so fit_window narrows the guide after the page was laid out
    monkeypatch.setattr(import_dialog, "screen_area", lambda widget: QRect(0, 0, 800, 800))
    settings.save_help_topic("importing#conflicts")
    dialog = HelpDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    assert dialog.width() < 860
    assert _current_key(dialog) == "importing#conflicts"
    assert _selected_keys(dialog) == ["importing#conflicts"]
    qtbot.waitUntil(lambda: _heading_near_top(dialog._browser, "4.4.7 Conflicts"), timeout=30000)


# -- A held left click selects the pressed row (plan 12-21, G-12-27 D3) ----------------------------------------


def _row_point(dialog: HelpDialog, key: str) -> QPoint:
    """The centre of a menu row in window coordinates, after scrolling the row into view."""
    toc = dialog._toc
    item = _find_item(dialog, key)
    toc.scrollToItem(item)
    return toc.viewport().mapTo(dialog, toc.visualItemRect(item).center())


def _shown_dialog(qtbot, topic: str) -> HelpDialog:
    dialog = HelpDialog(topic=topic)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    qtbot.wait(50)  # lets the fold queued by opening the topic run, so no stale one fires during a later press
    return dialog


@pytest.mark.parametrize("open_page, pressed", [
    ("generating", "importing"),
    ("library_tree", "importing"),
    ("kicad_detection", "importing"),
    ("importing", "restoring"),
])
def test_held_press_on_a_page_row_selects_that_row(qtbot, open_page, pressed):
    dialog = _shown_dialog(qtbot, open_page)
    item = _find_item(dialog, pressed)
    point = _row_point(dialog, pressed)
    window = dialog.windowHandle()

    QTest.mousePress(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
    qtbot.wait(150)  # several event-loop turns with the button down, as in a real press
    assert _find_item(dialog, open_page).isExpanded()  # nothing folded under the held button

    # a hand tremble: Qt drag-selects the row under the cursor
    QTest.mouseMove(window, point + QPoint(1, 0))
    qtbot.wait(20)
    QTest.mouseRelease(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point + QPoint(1, 0))

    assert _current_key(dialog) == pressed
    assert settings.load_help_topic() == pressed
    qtbot.waitUntil(
        lambda: _expanded_page_keys(dialog) == ({pressed} if item.childCount() else set()), timeout=30000
    )


def test_only_a_left_press_holds_the_menu(qtbot):
    dialog = _shown_dialog(qtbot, "generating")
    point = _row_point(dialog, "importing")
    window = dialog.windowHandle()

    QTest.mousePress(window, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, point)
    assert dialog._menu_held is False
    QTest.mouseRelease(window, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, point)

    QTest.mousePress(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
    assert dialog._menu_held is True
    QTest.mouseRelease(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
    assert dialog._menu_held is False


class _SwallowRelease(QObject):
    """Takes a mouse release away from every filter and widget installed before it."""

    def eventFilter(self, watched, event):
        return event.type() == QEvent.Type.MouseButtonRelease


def _lose_the_release(dialog: HelpDialog, point: QPoint) -> None:
    """Send a left release that neither the dialog's filter nor the menu receives."""
    swallow = _SwallowRelease(dialog)
    viewport = dialog._toc.viewport()
    viewport.installEventFilter(swallow)
    try:
        QTest.mouseRelease(dialog.windowHandle(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
    finally:
        viewport.removeEventFilter(swallow)


@pytest.mark.parametrize("how", ["release swallowed", "guide closed while held", "button still reported down"])
def test_keyboard_move_after_a_lost_release_still_folds(qtbot, monkeypatch, how):
    dialog = _shown_dialog(qtbot, "generating")
    point = _row_point(dialog, "importing")
    QTest.mousePress(dialog.windowHandle(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point)
    qtbot.wait(50)  # the fold now waits for the release

    try:
        if how == "release swallowed":
            _lose_the_release(dialog, point)
        elif how == "guide closed while held":
            dialog.close()
            qtbot.waitUntil(lambda: not dialog.isVisible(), timeout=30000)
            assert not dialog.isVisible()
            dialog.show()
            qtbot.waitExposed(dialog)
            assert _expanded_page_keys(dialog) == {"importing"}  # the waiting fold ran on the hide
        else:
            _lose_the_release(dialog, point)
            # Qt keeps reporting the left button down after a release that was lost with no hide
            monkeypatch.setattr(
                help_dialog, "QGuiApplication",
                types.SimpleNamespace(mouseButtons=lambda: Qt.MouseButton.LeftButton), raising=False,
            )

        before = _expanded_page_keys(dialog)
        dialog._toc.setFocus()
        QTest.keyClick(dialog._toc, Qt.Key.Key_End)  # the last row, "roadmap": a page without sections
        new_key = _current_key(dialog)
        assert new_key != "importing"
        page = new_key.partition("#")[0]
        expected = {page} if _find_item(dialog, page).childCount() else set()
        assert expected != before  # so the case can tell a fold from no fold
        qtbot.waitUntil(lambda: _expanded_page_keys(dialog) == expected, timeout=30000)
    finally:
        if how == "guide closed while held":
            QTest.mouseRelease(
                dialog.windowHandle(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point
            )


# -- The selected menu row stands out; the guide says where it reopens (plan 12-21, G-12-27) --------------------


def _row_colour(image, ratio: float, rect: QRect) -> QColor:
    """The colour of the image near the right edge of a row's cell, at the row's middle."""
    return QColor(image.pixel(int((rect.right() - 2) * ratio), int(rect.center().y() * ratio)))


def test_menu_selected_row_stands_out(qtbot):
    dialog = _shown_dialog(qtbot, "importing#conflicts")
    toc = dialog._toc
    assert isinstance(toc.itemDelegate(), help_dialog._MenuSelectionDelegate)
    image = toc.viewport().grab().toImage()
    ratio = image.devicePixelRatio()
    accent = QColor(ACCENT)

    selected = _row_colour(image, ratio, toc.visualItemRect(_find_item(dialog, "importing#conflicts")))
    # not an exact match: Fusion lays its translucent focus frame over the current row
    assert abs(selected.red() - accent.red()) <= 20, selected.name()
    assert abs(selected.green() - accent.green()) <= 20, selected.name()
    assert abs(selected.blue() - accent.blue()) <= 20, selected.name()

    other = _row_colour(image, ratio, toc.visualItemRect(_find_item(dialog, "importing#commit")))
    assert max(
        abs(other.red() - accent.red()), abs(other.green() - accent.green()), abs(other.blue() - accent.blue())
    ) > 20, other.name()


def test_menu_keeps_its_arrows_and_indentation(qtbot):
    dialog = _shown_dialog(qtbot, "importing#conflicts")
    toc = dialog._toc
    # no stylesheet reaches the menu, so Qt's stylesheet engine never draws its arrows or indentation
    assert toc.styleSheet() == ""
    assert dialog.styleSheet() == ""
    assert toc.indentation() > 0
    page_left = toc.visualItemRect(_find_item(dialog, "importing")).left()
    section_left = toc.visualItemRect(_find_item(dialog, "importing#conflicts")).left()
    assert section_left - page_left == toc.indentation()

    gen = _find_item(dialog, "generating")
    assert gen.childCount() > 0 and not gen.isExpanded()
    toc.scrollToItem(gen)
    qtbot.wait(10)
    rect = toc.visualItemRect(gen)
    image = toc.viewport().grab().toImage()
    ratio = image.devicePixelRatio()
    dark = [
        (x, y)
        for x in range(0, int((rect.left() - 1) * ratio))
        for y in range(int(rect.top() * ratio), int((rect.bottom() + 1) * ratio))
        if QColor(image.pixel(x, y)).lightness() < 160
    ]
    assert dark, "the folded page's expand arrow is not painted"


def test_help_library_folder_page():
    page = _page_text("library_folder")
    for text in (
        "New Library Collection...", "Open Library Collection...", "Use KiCad's Folder",
        "Recent Library Collections", "Show Library Folder in Explorer", "Library collection",
        "--library-root", "KICAD_LIBMGR_ROOT", "branch main", "Nothing is committed", "stay uncommitted",
        "Keep Current Variables is the default", "separate from Install Part and Generate Tables",
        "all your KiCad projects use the libraries in that folder",
        "A switch is refused, with a message box", "Now", "After", "Change Variables",
    ):
        assert text in page, text
    for old in ("Choose Library Folder", "Recent Library Folders", "Open Library Folder in", "Choose Folder...",
                "Change Folder...", "set by --library-root"):
        assert old not in page, old
    importing = _page_text("importing")
    assert "no parent option is shown" in importing
    assert "visible without scrolling" in importing
    # A11, A14: the action bar holds Import Part and Rescan right after it; neither is in the Library collection box
    assert "+ Import Part into Custom... button and Rescan right after it" in page
    assert "Rescan on the right" not in page
    assert "Rescan sits beside Select All and Deselect All" not in page
    assert "are in the same box, because they act" not in page
    assert "Custom row" not in page and "Custom row" not in importing
    assert "+ Import Part into Custom... button in the bar above the library lists" in importing
    assert "button in the Library collection box" not in importing
    assert (
        "Rescan, right after the green + Import Part into Custom... button in the bar above the lists, "
        "reads the library folder again"
    ) in _page_text("selecting")
    assert "at the right end of the bar" not in _page_text("selecting")


def test_selecting_page_says_the_ticks_wait_for_a_project():
    # A8: the ticks are the libraries of a project, so they wait until one is picked
    page = _page_text("selecting")
    assert "the ticks are the libraries of that project" in page
    assert "Select All and Deselect All are greyed out" in page
    assert "Until then the ticks cannot be changed either" in _page_text("generating")


def test_selecting_page_says_locked_ticks_look_greyed():
    # A12: a locked tick box is drawn greyed, the names and the status stay as they are
    page = _page_text("selecting")
    assert "Meanwhile the tick boxes look greyed" in page
    assert "the ticks are the libraries of that project" in page
    assert "Select All and Deselect All are greyed out" in page


def test_path_variable_section_says_when_it_stays_quiet():
    # WR-03, WR-02: an offer that cannot ask stays in the log; the catalog button says it; the question opens over its window
    page = _page_text("library_folder")
    assert "asks nothing and only the log says so" in page
    assert "Set Path Variables..." in page
    assert "The question opens over the window you used." in page
    assert "If you close that window before it shows, it opens over the main window." in page


# Every key the outline carried before the Library Folder page; Phase 19 keeps the saved last section by name
_KEYS_BEFORE_LIBRARY_FOLDER = (
    "overview", "_getting_started", "requirements", "how_to_run", "_on_launch", "kicad_detection",
    "repo_scan", "_how_to_use", "library_tree", "selecting", "generating", "importing", "migrating",
    "restoring", "filter", "shortcuts", "roadmap",
)


def test_help_outline_has_library_folder():
    on_launch = next(children for key, _label, children in TOC_STRUCTURE if key == "_on_launch")
    assert on_launch[0] == ("library_folder", "Library Folder")
    keys = {entry.key for entry in help_dialog.help_outline()}
    assert "library_folder" in keys
    for key in _KEYS_BEFORE_LIBRARY_FOLDER:
        assert key in keys, key


def test_help_says_the_guide_reopens_where_you_left_it():
    page = _page_text("shortcuts")
    for text in ("page or section you last chose", "scrolled to that heading", "only brought to the front"):
        assert text in page, text


def test_help_importing_fit_and_help_place():
    page = _page_text("importing")
    for text in ("at the top right", "only as tall as the result needs", "keeps your size"):
        assert text in page, text


def test_help_importing_result_two_columns():
    page = _page_text("importing")
    for text in ("two columns", "left column", "right column", "beside Close", "first line", "visible without scrolling"):
        assert text in page, text
    assert "below the install summary" not in page
    for name in ("Warnings", "Library list", "Library tables", "Files written", "Backup folder", "Open folder"):
        assert name in page, name


def test_catalog_page_explains_the_page_layout_and_the_states_of_17_39():
    """Plan 17-39 (owner check 17-38): the fixed bar, the result rule, the pin, Folders gone, the busy line."""
    intro = _catalog_section("What the catalog is")
    for claim in (
        "go into KiCad's add-on folder", "the others go into", "Installed, pinned", "Folders gone",
        "fixed bar", "message area", "only the facts above it scroll", "another library", "state changes",
        "close the window",
    ):
        assert claim in intro, claim
    kicad = _catalog_section("Libraries from KiCad's add-on list")
    for claim in (
        "KiCad is open. Close KiCad, then try again", "Refreshing the KiCad add-ons list in the main window...",
        "waiting bar", "Installed, pinned", "pin", "Folders gone", "Remove This Library", "not known",
        "Left out", "Same names",
    ):
        assert claim in kicad, claim
    problems = _catalog_section("If a library shows a problem")
    assert "from KiCad's list" not in problems  # Reinstall is for the libraries of ThirdParty only
    by_url = _catalog_section("Adding by web address")
    assert "already installed" in by_url


def test_user_guide_describes_install_pin_and_restore_with_the_project_rules():
    # plan 18-06: Install Part's shadowing note, Pin without a project, Restore Backup in KiCad's global folder
    importing = _page_text("importing").casefold()
    for claim in ("global lists", "amber note", "top of the recent list"):
        assert claim in importing, claim
    restoring = _page_text("restoring").casefold()
    for claim in ("global settings folder", "grey line", "nothing is refused", "folder of the picked kicad project"):
        assert claim in restoring, claim
    assert "defaults to the destination" not in restoring
    generating = _page_text("generating").casefold()
    assert "nothing is pinned" in generating
    assert "a message and the log say why" in generating


def test_importing_page_says_when_install_needs_a_project():
    # plan 18-18 (WR-04): an install into a listed library needs no project; a row to add or repoint does
    importing = _page_text("importing").casefold()
    assert "writes nothing and needs no project" in importing
    assert "open in kicad" in importing
    assert "a message, the library tables row and the log say why" in importing
    assert "library tables step shows its own message box" in importing
    assert "with no kicad project picked, or a folder that is not one, no list is written" not in importing


def test_overview_explains_messages():
    raw = HELP_PAGES["overview"]
    assert "<h3>Messages</h3>" in raw
    section = _page_text("overview").split("Messages", 1)[1].casefold()
    assert "message box" in section
    assert "only write to the log" in section


def test_windows_with_their_own_area_also_show_a_message():
    # plan 18-17 (A4): the import, catalog and migration windows show a refusal or failure in a message box as well
    for key in ("importing", "catalog", "migrating"):
        text = _page_text(key).casefold()
        assert "also shown in a message box over this window" in text, key
        assert "the log keep" in text, key


def test_catalog_page_names_the_refusal_and_discard_boxes():
    # plan 18-23 (A9b, WR-04): a licence page that opens with a refusal and a failed deletion also show a message box
    text = _page_text("catalog").casefold()
    assert "a licence page that opens with a refusal" in text
    assert "a downloaded copy that cannot be deleted" in text


# -- Phase 19 menu regroup (plan 19-06): the guide names the new menus, its section keys do not move ----------

# The (page, h3 anchor) pairs and the page and group keys of help_outline() before the menu regroup (66db2df).
# A saved last section is one of these keys, so a renamed heading would lose the owner's place (PITFALLS 32).
PINNED_SECTIONS = [
    ("overview", "messages"),
    ("installing", "install"), ("installing", "check-the-download"), ("installing", "windows-warnings"),
    ("installing", "git-for-windows"), ("installing", "updating"), ("installing", "uninstalling"),
    ("library_folder", "which-folder-is-used-at-start"), ("library_folder", "changing-the-library-folder"),
    ("library_folder", "the-setup-window"), ("library_folder", "new-library-collection"),
    ("library_folder", "kicad-path-variables-after-a-switch"), ("library_folder", "for-development-and-testing"),
    ("kicad_detection", "why-it-matters"), ("kicad_detection", "auto-detection"),
    ("kicad_detection", "manual-selection"),
    ("library_tree", "columns"), ("library_tree", "atomic-parts"), ("library_tree", "deleting-a-part"),
    ("selecting", "right-click-menu"),
    ("generating", "project-library-lists"), ("generating", "what-happens"),
    ("generating", "pin-atomic-libraries-in-kicad"),
    ("importing", "start"), ("importing", "items"), ("importing", "target-library"), ("importing", "footprint"),
    ("importing", "fields"), ("importing", "atomic-check"), ("importing", "conflicts"),
    ("importing", "replacing-a-part-that-is-already-installed"),
    ("importing", "install-and-result"), ("importing", "commit"), ("importing", "library-tables"),
    ("catalog", "what-the-catalog-is"), ("catalog", "adding-a-library"), ("catalog", "adding-by-web-address"),
    ("catalog", "libraries-from-kicad-s-add-on-list"), ("catalog", "if-a-library-cannot-be-added-yet"),
    ("catalog", "licences"), ("catalog", "updating"), ("catalog", "removing"),
    ("catalog", "if-a-library-shows-a-problem"), ("catalog", "update-checks"), ("catalog", "path-variables"),
    ("git", "the-git-menu"), ("git", "committing-your-changes"), ("git", "remote-push-and-pull"), ("git", "history"),
    ("git", "git-name-and-email"), ("git", "correcting-a-part"),
    ("migrating", "before-you-start"), ("migrating", "the-preview"), ("migrating", "run-and-result"),
    ("migrating", "afterwards"),
    ("restoring", "restore-process"),
    ("filter", "how-it-works"), ("filter", "per-source-scoping"),
]
PINNED_KEYS = [
    "overview", "_getting_started", "installing", "requirements", "how_to_run", "_on_launch", "library_folder",
    "kicad_detection", "repo_scan", "_how_to_use", "library_tree", "selecting", "generating", "importing",
    "catalog", "git", "migrating", "restoring", "filter", "shortcuts", "roadmap",
]


def test_section_keys_are_unchanged_by_the_menu_regroup():
    outline = help_dialog.help_outline()
    assert PINNED_SECTIONS == [(entry.page, entry.anchor) for entry in outline if entry.anchor]
    assert PINNED_KEYS == [entry.key for entry in outline if not entry.anchor]
    assert len(PINNED_SECTIONS) == 58 and len(PINNED_KEYS) == 21


def test_the_git_page_names_the_menu_and_the_window_in_plain_words():
    page = _page_text("git")
    assert help_dialog.page_sections("git") == [
        ("the-git-menu", "The Git menu"), ("committing-your-changes", "Committing your changes"),
        ("remote-push-and-pull", "Remote, push and pull"), ("history", "History"),
        ("git-name-and-email", "Git name and email"), ("correcting-a-part", "Correcting a part"),
    ]
    for text in ("Git → Commit Changes...", "Ctrl+Shift+C", "Other files", "Nothing to commit", "Commit"):
        assert text in page, text
    # the old label and the jargon of the Commit step are not on this page
    assert "Also record this version of Custom in the parent repository" in page
    assert "ref in the parent" not in page and "detached" not in page
    how_to_use = dict((key, children) for key, _label, children in help_dialog.TOC_STRUCTURE)["_how_to_use"]
    assert how_to_use[how_to_use.index(("catalog", "Library Catalog")) + 1] == ("git", "Git")  # right after the catalog


def test_the_commit_button_and_the_menu_item_are_named_where_a_part_is_left_uncommitted():
    """Plan 22-08: the action-bar paragraph, the Commit section of an import and the migration page say how to come back."""
    selecting = _page_text("selecting")
    assert "Commit Changes (n)" in selecting and "Git → Commit Changes..." in selecting
    assert "right after Rescan" in selecting and "nothing pops up" in selecting
    assert "come back to the app from another program" in selecting and "without a Rescan" in selecting
    importing = _page_text("importing")
    assert "Commit Changes (n)" in importing and "Git → Commit Changes... commits it later" in importing
    migrating = _page_text("migrating")
    assert "committed later: use Git → Commit Changes... for that" in migrating
    # the old advice to commit by hand is gone from every page
    assert not any("commit manually" in _page_text(key) for key in HELP_PAGES)


# -- Phase 21 (plan 21-13): installing and updating ---------------------------------------------------------

def test_installing_page_covers_install_update_and_git():
    from kicad_lib_manager import release_check
    from kicad_lib_manager.catalog import ops as catalog_ops

    getting_started = next(children for key, _label, children in TOC_STRUCTURE if key == "_getting_started")
    assert getting_started[0] == ("installing", "Installing and Updating")
    page = _page_text("installing")
    for token in (
        "Installing and Updating",
        "KiCad-Library-Manager-",
        ".sha256",
        "Get-FileHash",
        "More info",
        "Run anyway",
        "Smart App Control",
        "https://git-scm.com/download/win",
        "Download Version",
        "never downloads or installs",
        "Settings",
        "Git was not found.",
        "Start menu",
    ):
        assert token in page, token
    # the page quotes the real texts of the code
    assert catalog_ops.GIT_MISSING_AT_START.startswith("Git was not found.")
    assert release_check.menu_text(release_check.Release((9, 9, 9), "v9.9.9")).replace("&", "").startswith(
        "Download Version"
    )
    # the SHA-256 check comes before the Windows warnings
    assert page.index("Get-FileHash") < page.index("More info")
    # the app never updates itself, and the Git line is a log line, never a dialog
    assert "never downloads or installs anything itself" in page
    assert "no message box" in page
    # the old freeze tools are not named in the guide
    assert "pyinstaller" not in page.casefold() and "nuitka" not in page.casefold()
    # sections in page order
    assert [label for _anchor, label in help_dialog.page_sections("installing")] == [
        "Install", "Check the download", "Windows warnings", "Git for Windows", "Updating", "Uninstalling",
    ]


def test_requirements_say_the_installer_needs_no_python():
    page = _page_text("requirements")
    assert "needs no Python" in page
    assert "Git for Windows" in page
    assert "From source" in page
    assert "Python 3.14" in page and "PySide6" in page
    how_to_run = _page_text("how_to_run")
    assert "Start menu" in how_to_run
    assert "KiCad Library Manager" in how_to_run
    assert how_to_run.index("Start menu") < how_to_run.index("kicad_lib_manager.py")


def test_roadmap_no_longer_promises_an_executable():
    page = _page_text("roadmap")
    assert "Standalone executable" not in page
    assert "PyInstaller" not in HELP_PAGES["roadmap"] and "Nuitka" not in HELP_PAGES["roadmap"]
    assert "https://github.com/sylvanoMTL/kicad-lib-manager" in HELP_PAGES["roadmap"]
    assert "kicad_libraries" not in HELP_PAGES["roadmap"]


def test_guide_without_a_saved_place_opens_on_its_first_page(qtbot):
    settings.get_settings().remove("help/last_topic")
    assert settings.load_help_topic() is None
    dialog = HelpDialog()
    qtbot.addWidget(dialog)
    assert _current_key(dialog) == "overview"


def test_library_folder_page_names_the_settings_menu_and_the_dialog():
    page = _page_text("library_folder")
    path = "Settings → Library Folder → "
    items = (
        "Open Library Collection...", "New Library Collection...", "Use KiCad's Folder",
        "Recent Library Collections", "Show Library Folder in Explorer",
    )
    positions = []
    for item in items:
        assert path + item in page, item
        positions.append(page.index(path + item))
    assert positions == sorted(positions), "Open is listed before New, as in the menu"
    assert "File →" not in page
    section = _section_text("library_folder", "KiCad path variables after a switch")
    for claim in (
        "Variable", "Now", "After", "Keep Current Variables is the default", "Change Variables",
        "KiCad settings file", "Settings → KiCad Path Variables...", "KiCad already uses these folders.",
        "Close", "separate from Install Part and Generate Tables",
        "all your KiCad projects use the libraries in that folder", "asks nothing and only the log says so",
        "The question opens over the window you used.",
    ):
        assert claim in section, claim
    assert "message box" not in section
    assert "No is the default" not in page


def test_kicad_detection_page_names_the_settings_item():
    page = _page_text("kicad_detection")
    assert "Settings → Set KiCad Footprint Path..." in page
    assert "Ctrl+K" in page


def test_guide_names_no_old_file_menu_path():
    for key in HELP_PAGES:
        text = _page_text(key)
        assert "in the File menu" not in text, key
        for path in re.findall(r"File → [A-Za-z' ]+(?:\.\.\.)?", text):
            assert path.startswith("File → Import Part..."), (key, path)
    selecting = _page_text("selecting")
    for claim in ("Libraries → Select All", "Deselect All", "Libraries → Rescan Libraries", "Ctrl+Shift+R"):
        assert claim in selecting, claim
    assert "Libraries → Check Atomic Parts..." in _page_text("library_tree")
    generating = _page_text("generating")
    for claim in ("KiCad → Generate Tables", "Ctrl+G", "Settings → Pin Atomic Libraries in KiCad..."):
        assert claim in generating, claim
    assert "Libraries → Migrate to Atomic Libraries..." in _page_text("migrating")
    assert "KiCad → Restore Backup..." in _page_text("restoring")
    for key in ("generating", "importing"):
        assert "Settings → Library Folder → Use KiCad's Folder" in _page_text(key), key
    importing = _page_text("importing")
    assert "File → Import Part..." in importing
    assert "Set KiCad Footprint Path... in the Settings menu" in importing


def _section_text(page_key: str, heading: str) -> str:
    """The text of one h3 section of a page: from its heading to the next heading."""
    html = HELP_PAGES[page_key]
    start = html.index(f"<h3>{heading}</h3>")
    end = html.find("<h3>", start + 1)
    text = html_module.unescape(re.sub(r"<[^>]+>", "", html[start:end if end > 0 else None]))
    return re.sub(r"\s+", " ", text)


def test_the_git_page_explains_the_two_scopes_and_the_one_rule_of_the_account_wide_identity():
    """Plan 22-10: the section says what is written where, and that nothing account-wide is replaced without the tick."""
    page = _page_text("git")
    section = page[page.index("Git name and email"):]
    for text in (
        "Git → Git Name and Email...", "Save for Custom", "Save for All Repositories", "Replace for All Repositories",
        "Use these for all my repositories on this Windows account", "Custom only", "all your repositories",
        "not set", "never replaced without that tick", "users.noreply.github.com", "closing it checks again",
        "Check again",
    ):
        assert text in section, text
    assert "Nothing is guessed from your Windows account" in section
    table = page[page.index("The Git menu"):page.index("Committing your changes")]
    assert "Git Name and Email..." in table and "never waits" in table


def test_the_git_page_says_when_nothing_needs_saving_and_what_the_box_reaches():
    """Follow-up of plan 22-10 (the owner's look): the notice, the Save rule and the line under the box."""
    page = _page_text("git")
    section = page[page.index("Git name and email"):]
    for text in (
        "Git already has your name and email, so you can close this window",
        "Nothing to save: Git already uses this name and email.",
        "Custom included and also in other programs",
        "repositories with their own name and email keep them",
    ):
        assert text in section, text


def test_the_git_page_has_a_history_section_before_git_name_and_email_that_says_what_it_shows_and_how_to_undo():
    """Plan 22-12: the section stands between Committing your changes and Git name and email (plan 22-13 adds Remote before it)."""
    labels = [label for _anchor, label in help_dialog.page_sections("git")]
    assert labels.index("Committing your changes") < labels.index("History") < labels.index("Git name and email")
    section = _section_text("git", "History")
    for text in (
        "Git → History...", "Reading the history of Custom...", "newest commits first", "7-character id",
        "Showing the newest 500 commits.", "Files changed", "which parts a commit held", "more than 200 files",
        "No commits yet.", "Git → Commit Changes...", "no right-click menu", "exactly as they were written", "Close", "F1",
        # plan 22-31 (D-17): the undo, what it needs and what it never does
        "Undo This Commit...", "Keep Commit", "No commit is removed from the history", "while no later commit changed the same files",
    ):
        assert text in section, text
    assert "Pull does not bring back what you deleted." in _section_text("git", "Remote, push and pull")
    for page, heading in (("git", "Correcting a part"), ("library_tree", "Deleting a part")):
        assert "Undo This Commit..." in _section_text(page, heading)
    table = _page_text("git")
    table = table[table.index("The Git menu"):table.index("Committing your changes")]
    assert "History..." in table and "never waits either" in table
    assert not [word for word in ("HEAD", "ref", "origin", "upstream", "staged", "merge") if re.search(rf"\b{word}\b", section)]


def test_the_git_page_has_a_remote_section_between_committing_and_history_in_plain_words():
    """Plan 22-13: the section `Remote, push and pull` stands between Committing your changes and History."""
    labels = [label for _anchor, label in help_dialog.page_sections("git")]
    assert labels.index("Committing your changes") < labels.index("Remote, push and pull") < labels.index("History")
    section = _section_text("git", "Remote, push and pull")
    for text in (
        "A remote is a copy of Custom kept on GitHub", "Git → Remote...", "nothing in that window contacts GitHub by itself",
        "never creates, renames or deletes anything on GitHub", "an empty repository on GitHub", "no README",
        "https://github.com/owner/repository", "Save Remote", "None set yet", "says by itself whether there is something to do",
        "available only when pressing it would change something", "Remove Remote", "Keep Remote",
        "nothing on GitHub is deleted", "Only https addresses are accepted", "never stored, shown or written to the log",
        "never asks for, sees or stores your password", "Not pushed: Custom has no remote yet",
    ):
        assert text in section, text
    table = _page_text("git")
    table = table[table.index("The Git menu"):table.index("Committing your changes")]
    assert "Remote..." in table and table.index("Remote...") < table.index("History...")
    assert "Remote... never waits" in table
    assert not [word for word in ("HEAD", "ref", "origin", "upstream", "staged", "merge", "token") if re.search(rf"\b{word}\b", section)]


def test_the_git_page_explains_check_address_and_check_remote_in_plain_words():
    """Plan 22-14: the Check Remote row, the Check Address and Check Remote paragraphs, the Create-it-empty sentence."""
    section = _section_text("git", "Remote, push and pull")
    for text in (
        "Choose Private there if only you should see your parts", "Check Address", "saves nothing", "Cancel Check",
        "Git → Check Remote", "you have 2 commits to push and 1 commit to pull", "It changes no file of Custom",
        "only a press on Check Remote or Check Address does", "a browser window", "never asks for, sees or stores your password",
        "after 15 seconds without an answer", "Cancel in the small window stops the step and changes nothing",
        "was not made from Custom", "no sign-in helper",
    ):
        assert text in section, text
    table = _page_text("git")
    table = table[table.index("The Git menu"):table.index("Committing your changes")]
    assert "Check Remote" in table and table.index("Check Remote") < table.index("Remote...")
    assert "Check Remote never waits either" in table
    assert not [word for word in ("HEAD", "ref", "origin", "upstream", "staged", "merge", "token", "credential") if re.search(rf"{word}", section)]


def test_the_git_page_explains_push_in_plain_words_and_says_what_it_does_not_send():
    """Plan 22-15: the Push row, what is sent, what is not, the refusals and what Cancel means for a push."""
    section = _section_text("git", "Remote, push and pull")
    for text in (
        "Git → Push", "the commits of the branch Custom is on", "all the missing ones in one step, or nothing",
        "never overwrites anything on GitHub", "never deletes anything there", "no other branch, no tag and not the parent repository",
        "creates the branch there and links it", "Pushed 2 commits to github.com (branch main).", "Push (2 commits)",
        "without asking GitHub", "Nothing to push", "Push does nothing by itself: not after a commit and not after an import",
        "Push sends only what is committed", "Parts that are not committed yet stay in Custom", "Git → Commit Changes...",
        "use Git → Pull first, then push again", "private email address", "Git → Git Name and Email...",
        "@users.noreply.github.com", "protected branch", "more than 100 MB", "Show lists what GitHub said",
        "does not know whether they arrived", "press Git → Check Remote to see what GitHub has",
    ):
        assert text in section, text
    table = _page_text("git")
    table = table[table.index("The Git menu"):table.index("Committing your changes")]
    assert "Push" in table and table.index("Check Remote") < table.index("Push") < table.index("Remote...")
    assert "Parts that are not committed are not sent" in table
    assert "Push never waits either" in table


def test_the_git_page_explains_pull_the_combine_the_same_file_refusal_the_undo_and_the_lines_after_it():
    """Plan 22-17: the Pull row and paragraphs, in plain words (no merge, no conflict jargon beyond the words the window uses)."""
    section = _section_text("git", "Remote, push and pull")
    for text in (
        "Git → Pull", "It applies only clean updates", "contacts GitHub only when you press it",
        "Custom moves forward to what GitHub holds", "nothing is committed",
        "your own changes that are not committed stay as they are",
        "Pulled 1 commit from github.com. 3 files changed in Custom.", "Pull (1 commit)", "Nothing to pull",
        "combines them in one new commit named Combine changes from github.com", "Git → Git Name and Email...",
        "Your own commits are never rewritten", "Git → Push sends yours afterwards",
        "nothing is changed: the app never mixes two versions of a KiCad library file",
        "no library file ever holds conflict marks", "for example GitHub Desktop", "then press Check Remote",
        "differ only by capital letters", "a file and a folder of the same name",
        # changed in plan 22-28: a save made while the pull works is kept, and Git LFS files are refused
        "What you save is kept, also when you save a file in KiCad while the pull works",
        "the update stays and so does your version, as a change that is not committed yet",
        "puts back every file that still holds what the update wrote", "a file you saved meanwhile stays as you saved it",
        "kept in Git LFS", "stopped after five minutes",
        "your own files that are not committed or not tracked are never touched", "names it and says what to do",
        "Cancel works until the files are written", "cannot be stopped halfway",
        "Custom is read again and your ticks stay", "no longer passes the atomic rule", "nothing is undone for them",
        "naming both folders", "another program has open (KiCad, for example)",
    ):
        assert text in section, text
    table = _page_text("git")
    table = table[table.index("The Git menu"):table.index("Committing your changes")]
    assert table.index("Push") < table.index("Pull") < table.index("Remote...")
    assert "Pull (1 commit)" in table and "Pull waits like Commit Changes..." in table
    assert "while the Commit Changes window is open" in table


def test_the_library_tree_page_explains_deleting_a_part_before_the_user_tries_it():
    """Plan 22-19: what the question lists, why Keep Part is the safe answer, the missing symbol, the emptied library."""
    sections = help_dialog.page_sections("library_tree")
    assert sections[-1] == ("deleting-a-part", "Deleting a part")  # the last section of the page, after the atomic parts
    text = _section_text("library_tree", "Deleting a part")
    for phrase in (
        "right-click it in the Symbols list and choose Delete Part...", "Libraries → Delete Part...", "Only parts of Custom",
        "never needs Git", "What will be deleted", "Files that stay", "no other part uses them",
        "Keep Part is the safe answer", "Enter, Esc and the close box all choose it", "Only a click on Delete Part deletes",
        "copied to a backup folder first", "every file is put back",
        "will show a missing symbol", "Symbol Editor", "stays visible in KiCad until it is deleted there too",
        "the library file is deleted too", "Generate Tables then removes the library's row", "no other row is touched",
        "Part Deleted", "Remove LM324N from Atomic_Amplifier_Operational", "Nothing is committed until you click Commit",
        "Commit Changes (n)", "Git → Commit Changes...", "Removed", "the backup is then the only copy",
    ):
        assert phrase in text, phrase
    for word in ("HEAD", "staged", "upstream", "origin", "merge"):
        assert word not in text, word


def test_the_git_page_ends_with_correcting_a_part_delete_and_replace():
    """Plan 22-19 wrote the delete half, plan 22-21 adds the replace half; the pinned h3 pairs only grew."""
    assert help_dialog.page_sections("git")[-1] == ("correcting-a-part", "Correcting a part")
    text = _section_text("git", "Correcting a part")
    for phrase in (
        "without a terminal", "Delete Part...", "Keep Part is the safe answer", "never committed", "Part Deleted",
        "Commit Changes (n)", "Git → Commit Changes... lists it as Removed", "Git → History...", "Git → Push",
        # the replace half
        "import the corrected package again", "Replace the installed part", "Keep mine",
        "a field you added yourself stays unless you take its tick off", "Replace LM358N in Atomic_Amplifier_Operational",
    ):
        assert phrase in text, phrase
    for word in ("HEAD", "staged", "upstream", "origin", "merge"):
        assert word not in text, word


def test_importing_explains_replacing_a_part_that_is_already_installed():
    assert help_dialog.page_sections("importing")[7] == (
        "replacing-a-part-that-is-already-installed", "Replacing a part that is already installed"
    )
    text = _section_text("importing", "Replacing a part that is already installed")
    for phrase in (
        "LM358N is already installed in Atomic_Amplifier_Operational.", "Replace the installed part",
        "The app never ticks it for you.",
        "LM358N is already installed. Tick Replace the installed part to replace it, or choose Rename below to keep both.",
        "Overwrite for the part's own symbol, footprint or 3D model is the same as ticking the box",
        "What differs", "Keep mine", "starts ticked, so it is still there after the replace",
        "Files that will be removed", "backed up first", "Files kept for other parts",
        "close its Symbol Editor first", "not committed yet", "Replace Part", "Replaced LM358N in Atomic_Amplifier_Operational",
        "Files removed", "Replace LM358N in Atomic_Amplifier_Operational", "the old part is still in the library",
    ):
        assert phrase in text, phrase
    for word in ("ki_keywords", "ki_fp_filters", "HEAD", "staged", "S-expression"):
        assert word not in text, word


def test_no_page_holds_the_old_no_op_sentence():
    for key, page in HELP_PAGES.items():
        assert "Nothing to install" not in page, key
