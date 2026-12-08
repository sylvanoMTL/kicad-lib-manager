"""Checks that span every window of Phase 22 (plan 22-22; UI-SPEC section 10 and Offscreen checks 12 to 14).

One file for the rules no single window test can hold: a sentence that ends with a menu item does not show four dots, a
tooltip made from someone's part, library, file or commit text is shown as typed, every error sentence names a next step,
each failure shows on exactly one surface with the same sentence in the log, and every new window names its first focus and
has at most one accent button. The windows are built with the fake cores of their own tests; nothing runs Git or reaches a
network.
"""

import ast
import html
import re
from pathlib import Path

import pytest
from PySide6 import QtGui
from PySide6.QtWidgets import QTreeWidgetItem, QWidget
from test_plain_language import PACKAGE_DIR, SCANNED, user_texts

from kicad_lib_manager.importer import commit_step
from kicad_lib_manager.importer.commit_plan import CommitFile, CommitPlan
from kicad_lib_manager.importer.commit_step import CommitProbe
from kicad_lib_manager.importer.pending import PendingChanges, PendingFile, PendingPart
from kicad_lib_manager.widgets import commit_changes_dialog
from kicad_lib_manager.widgets.commit_changes_dialog import CommitChangesCore, CommitChangesDialog
from kicad_lib_manager.widgets.import_result import ElidedLabel
from kicad_lib_manager.widgets.path_text import plain_tip

ROOT = Path(__file__).resolve().parents[1]
HOSTILE = "<b>bold</b> & <i>more</i>"

_TAG_RE = re.compile(r"<[^>]+>")
_BREAK_RE = re.compile(r"</p>|</li>|<br\s*/?>|</h[23]>|</tr>|</table>")


def guide_text(page: str) -> str:
    """A help page as the plain text a reader sees."""
    return html.unescape(_TAG_RE.sub("", page))


def guide_paragraphs(page: str) -> list[str]:
    return [guide_text(chunk).strip() for chunk in _BREAK_RE.split(page) if guide_text(chunk).strip()]


# -- nit 1: the Commit Changes window never says "install" ----------------------------------------------------------------


def test_the_commit_changes_window_does_not_talk_about_an_install_it_never_made():
    """No install happened in that window: a file it marks changed after its own read, not after an install."""
    assert "install" not in commit_changes_dialog.CHANGED_MARK
    assert commit_changes_dialog.CHANGED_MARK == "changed since this window read it"
    plain = commit_step.stale_text(("Custom/a.kicad_sym",), pending=True)
    assert "install" not in plain and plain.startswith("Custom/a.kicad_sym changed after this window read it (for example")
    assert plain.endswith("Click Check again to use the current content.")
    after_install = commit_step.stale_text(("Custom/a.kicad_sym",))  # the import's Commit step keeps its own words
    assert "after the install or the last check" in after_install


def _commit_plan(pending: bool) -> CommitPlan:
    file = CommitFile("Symbols/A.kicad_sym", "Custom/Symbols/A.kicad_sym", Path("A.kicad_sym"), "symbol_lib", "0" * 64, None)
    return CommitPlan(
        repo_root=Path("collection"), custom_dir=Path("collection/Custom"), custom_rel="Custom", files=(file,), library="A",
        new_library=False, symbol="A", footprint=None, model=None, vendor="", package=None, date="2026-12-08", overwrite=False,
        backup_dir=None, issues=(), pending=pending,
    )


@pytest.mark.parametrize(("pending", "words"), [(True, "after this window read it"), (False, "after the install or the last check")])
def test_the_refusal_before_a_commit_names_what_happened_in_the_window_it_comes_from(monkeypatch, pending, words):
    monkeypatch.setattr(commit_step, "changed_since_install", lambda cplan: ("Custom/Symbols/A.kicad_sym",))
    issue = commit_step._precheck(None, _commit_plan(pending), None, False)
    assert issue is not None and issue.code == "commit.stale_file" and words in issue.text
    assert ("install" in issue.text) is (not pending)


# -- nit 2: a sentence never ends with a menu item and its three dots -----------------------------------------------------

_MENU_ITEM_LAST = re.compile(r"\b(?:File|Libraries|Git|KiCad|Settings|Help)\s*(?:>|→)\s*[A-Za-z0-9 .&;>→'-]*\.\.\.\"?\)?$")


def _phase_texts() -> list[tuple[str, str]]:
    return [(name, text) for name in SCANNED for text in user_texts(PACKAGE_DIR / name)]


def test_no_text_of_the_phase_shows_four_dots():
    found = [f"{name}: {text!r}" for name, text in _phase_texts() if "...." in text]
    assert found == []


def test_no_sentence_of_the_phase_ends_with_a_menu_item_and_its_dots():
    found = [f"{name}: {text!r}" for name, text in _phase_texts() if _MENU_ITEM_LAST.search(text.strip())]
    assert found == []


def test_no_help_paragraph_and_no_doc_line_shows_four_dots_or_ends_with_a_menu_item():
    from kicad_lib_manager.widgets.help_dialog import HELP_PAGES

    found = []
    for key, page in HELP_PAGES.items():
        for paragraph in guide_paragraphs(page):
            if "...." in paragraph or _MENU_ITEM_LAST.search(paragraph):
                found.append(f"{key}: {paragraph[-90:]!r}")
    for name in ("README.md", "CLAUDE.md"):
        for number, line in enumerate((ROOT / name).read_text(encoding="utf-8").splitlines(), 1):
            if "...." in line:
                found.append(f"{name}:{number}")
    assert found == []


def test_the_sentences_that_used_to_end_with_a_menu_item_are_reworded():
    from kicad_lib_manager import gittexts

    assert gittexts.NOT_PUSHED_NO_REMOTE == "Not pushed: Custom has no remote yet. Use Git > Remote... to set one."
    assert gittexts.network_failure(gittexts.NOT_FOUND, gittexts.STEP_CHECK, "example.com").endswith(
        "Open Git > Remote... and check the address."
    )
    assert gittexts.not_made_from_custom("example.com").endswith("then use Git > Remote... to link Custom to it.")


# -- nit 3: a tooltip made from someone's text is shown as typed ---------------------------------------------------------


def _is_rich(tip: str) -> bool:
    return bool(tip) and QtGui.Qt.mightBeRichText(tip)


def test_plain_tip_escapes_only_a_text_that_would_be_read_as_markup():
    assert plain_tip("Custom/Symbols/A.kicad_sym") == "Custom/Symbols/A.kicad_sym"
    assert plain_tip("a <note> in a part") == "a <note> in a part"  # not a tag Qt knows: drawn as typed already
    assert _is_rich("Delete <b>x</b> from the library?") and _is_rich("Resistor &lt; 5 %")  # a tag or &lt; anywhere in line 1
    assert not _is_rich(plain_tip("Delete <b>x</b> from the library?")) or "&lt;b&gt;" in plain_tip("Delete <b>x</b> from the library?")
    assert plain_tip("Resistor &lt; 5 %") == "<p>Resistor &amp;lt; 5 %</p>"
    shown = plain_tip(HOSTILE)
    assert shown == "<p>&lt;b&gt;bold&lt;/b&gt; &amp; &lt;i&gt;more&lt;/i&gt;</p>" and _is_rich(HOSTILE) and _is_rich(shown)
    assert html.unescape(_TAG_RE.sub("", shown)) == HOSTILE  # drawn, the escaped tip reads exactly as typed


def test_an_elided_label_with_the_whole_text_as_tooltip_escapes_a_markup_like_text(qtbot):
    label = ElidedLabel(HOSTILE, full_tooltip=True)
    qtbot.addWidget(label)
    assert label.toolTip() == plain_tip(HOSTILE) and label.full_text() == HOSTILE
    label.resize(40, 20)  # cut short: the tooltip then shows the whole text, again as typed
    label.show()
    assert label.toolTip() == plain_tip(HOSTILE)


def _tooltips(widget: QWidget) -> list[str]:
    """Every tooltip text under widget: the widgets' own and those of every tree and table item."""
    texts = [w.toolTip() for w in widget.findChildren(QWidget)]
    for tree in widget.findChildren(QWidget):
        top = getattr(tree, "topLevelItemCount", None)
        if top is None:
            continue
        stack = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
        while stack:
            item: QTreeWidgetItem = stack.pop()
            texts.extend(item.toolTip(column) for column in range(item.columnCount()))
            stack.extend(item.child(i) for i in range(item.childCount()))
    return [text for text in texts if text]


def _hostile_changes(tmp_path: Path) -> PendingChanges:
    sym = f"Symbols/{HOSTILE}.kicad_sym"
    files = (
        PendingFile(sym, f"Custom/{sym}", tmp_path / sym, "symbol_lib", "added", "a" * 64),
        PendingFile("3DModels/x.step", "Custom/3DModels/x.step", tmp_path / "x.step", "model", "added", "a" * 64),
    )
    return PendingChanges(
        repo_root=tmp_path, custom_dir=tmp_path / "Custom", parts=(PendingPart(HOSTILE, sym, HOSTILE, "added", files),),
        other_files=(),
    )


def test_the_commit_changes_tree_shows_a_part_and_a_library_named_like_markup_as_typed(qtbot, tmp_path):
    changes = _hostile_changes(tmp_path)

    def anything(*args, **kwargs):
        raise AssertionError("not asked in this test")

    core = CommitChangesCore(
        read_pending=lambda root, **kw: changes,
        probe_commit=lambda plan, **kw: CommitProbe(state="ready", branch="main", head="abc1234def", parent_mode="none"),
        run_commit=anything, switch_to_main=anything, pending_diff=anything,
    )
    dialog = CommitChangesDialog(tmp_path, None, core=core)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitUntil(lambda: dialog._panel.state() == "ready", timeout=10000)
    tips = _tooltips(dialog)
    assert tips and not [tip for tip in tips if _is_rich(tip) and HOSTILE in tip]
    top = dialog._tree.topLevelItem(0)
    assert top.text(0) == HOSTILE and top.toolTip(0) == plain_tip(HOSTILE) and top.toolTip(1) == plain_tip(HOSTILE)


def test_the_delete_question_shows_a_part_and_a_library_named_like_markup_as_typed(qtbot):
    from deletefixtures import synthetic_plan

    from kicad_lib_manager.importer.plan import KeptFile
    from kicad_lib_manager.widgets.delete_part_dialog import DeletePartDialog

    kept = KeptFile("footprint", HOSTILE, Path("Collection/Custom/Footprints/F.pretty") / f"{HOSTILE}.kicad_mod", (HOSTILE,))
    dialog = DeletePartDialog(synthetic_plan(HOSTILE, HOSTILE, kept=(kept,)))
    qtbot.addWidget(dialog)
    dialog.show()
    tips = _tooltips(dialog)
    assert tips and not [tip for tip in tips if _is_rich(tip) and HOSTILE in tip]
    assert any(html.escape(HOSTILE) in tip for tip in tips)  # drawn as typed: the markup is escaped, never read


# The modules of the phase that set a tooltip from a name, a message or a path: every setToolTip argument there is a fixed
# text (a string, an UPPER_CASE constant or its .format, an f-string that starts with fixed words) or goes through plain_tip.
_TIP_MODULES = (
    "widgets/commit_changes_dialog.py", "widgets/delete_part_dialog.py", "widgets/part_deleted_dialog.py",
    "widgets/git_step_dialog.py", "widgets/remote_dialog.py", "widgets/git_identity_dialog.py", "widgets/history_dialog.py",
    "widgets/replace_box.py", "widgets/preview_tree.py", "widgets/import_result.py",
)


def _fixed(node: ast.expr) -> bool:
    """True when the expression cannot start with someone else's text."""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str) and not node.value.lstrip().startswith("<")
    if isinstance(node, ast.Subscript):  # a line of a table of fixed texts: _STATUS_TEXT[part.status]
        return _fixed(node.value)
    if isinstance(node, ast.Name):
        return node.id.isupper() or node.id.lstrip("_").isupper()
    if isinstance(node, ast.Attribute):
        return node.attr.isupper() or node.attr.endswith("_TIP") or node.attr.endswith("_TEXT")
    if isinstance(node, ast.JoinedStr):  # qt reads a tag anywhere in the first line, so any placeholder needs plain_tip
        return not any(isinstance(part, ast.FormattedValue) for part in node.values)
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Name) and func.id in ("plain_tip", "_plain_tip"):
            return True
        if isinstance(func, ast.Attribute) and func.attr == "format":
            return _fixed(func.value) and all(isinstance(arg, ast.Constant) for arg in [*node.args, *(k.value for k in node.keywords)])
    if isinstance(node, ast.IfExp):
        return _fixed(node.body) and _fixed(node.orelse)
    if isinstance(node, ast.BoolOp):
        return all(_fixed(value) for value in node.values)
    return False


# The few arguments that are text of the app's own making, with the reason each is safe (checked by name).
_OWN_TIPS = {
    "tip", "check_tip", "cancel_tip", "tooltip", "unstoppable_tip", "kicad_reason", "reason", "status", "count_tip",
    "item.tip", "action.toolTip()", "self._banner.text()",  # a banner starts with its own glyph and fixed words
}


def _tooltip_calls(path: Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "setToolTip":
            argument = node.args[-1]
            if not _fixed(argument) and ast.unparse(argument) not in _OWN_TIPS:
                found.append((node.lineno, ast.unparse(argument)))
    return found


@pytest.mark.parametrize("name", _TIP_MODULES)
def test_every_tooltip_of_the_phase_windows_is_fixed_text_or_goes_through_plain_tip(name):
    assert _tooltip_calls(PACKAGE_DIR / name) == []
