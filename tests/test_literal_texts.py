"""Every text of the app is drawn as written: no `&` is lost (Phase 22, plan 25).

Qt takes a single `&` in the text of a button, tick box, menu item, tab or buddy label as the mark of a shortcut
key and does not draw it, so "Preview & apply 2 fixes" read "Preview  apply 2 fixes" and a source named `A&B` read
"Skip AB". A literal `&` is written `&&`; a name that comes from the user's data goes through
`widgets.mnemonics.literal`. A mnemonic written on purpose is an `&` directly in front of a letter ("Check
&Atomic Parts..."); that is never an error. The scan below finds the other kind in every string of the package:
an `&` that stands for the word "and" (a space or the end of the text behind it).
"""

import ast
import re
from pathlib import Path

import pytest
from PySide6.QtGui import QKeySequence

from kicad_lib_manager.widgets import mnemonics
from kicad_lib_manager.widgets.scan_progress import ScanProgressDialog

PACKAGE = Path(mnemonics.__file__).resolve().parent.parent
AMPERSAND_FOR_AND = re.compile(r"&(?=\s|$)")

# Texts with an `&` for "and" that no button, tick box, menu item, tab or buddy label draws: (file, text).
NOT_A_SHORTCUT_TEXT = {
    ("importer/preview.py", "Skip - keep & link"),  # the detail cell of a preview tree row
}


def _docstrings(tree: ast.AST) -> set[int]:
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                found.add(id(first.value))
    return found


def _strings(source: str):
    """(line, text) of every string of the source; an f-string is one text with a NUL where a value goes."""
    tree = ast.parse(source)
    skip = _docstrings(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            skip.update(id(part) for part in node.values)  # the pieces are read as one text below
            pieces = [part.value if isinstance(part, ast.Constant) else "\0" for part in node.values]
            yield node.lineno, "".join(str(piece) for piece in pieces)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
            yield node.lineno, node.value


def test_no_text_of_the_app_has_a_lone_ampersand_that_a_button_would_swallow():
    found = []
    for path in sorted(PACKAGE.rglob("*.py")):
        rel = path.relative_to(PACKAGE).as_posix()
        for line, text in _strings(path.read_text(encoding="utf-8")):
            plain = text.replace("&&", "")  # a doubled & is drawn as one: right
            if text == "&":
                continue  # the argument of an escape call (`.replace("&", "&&")`), not a text that is drawn
            if AMPERSAND_FOR_AND.search(plain) and (rel, text) not in NOT_A_SHORTCUT_TEXT:
                found.append(f"{rel}:{line}: {text!r}")
    assert found == [], "write && for a literal & in a text that a button, tick box, menu item or tab draws"


def test_the_scan_sees_a_lost_ampersand_and_a_doubled_one(tmp_path):
    bad = ['label = "Preview & apply 2 fixes"', 'label = "Save &"']
    good = ['label = "Preview && apply 2 fixes"', 'label = "Check &Atomic Parts..."', 'label = "W&uuml;rth"']
    assert all(any(AMPERSAND_FOR_AND.search(t.replace("&&", "")) for _, t in _strings(code)) for code in bad)
    assert not any(AMPERSAND_FOR_AND.search(t.replace("&&", "")) for code in good for _, t in _strings(code))


def test_literal_doubles_every_ampersand():
    assert mnemonics.literal("A&B") == "A&&B"
    assert mnemonics.literal("A&&B") == "A&&&&B"
    assert mnemonics.literal("plain") == "plain"
    assert QKeySequence.mnemonic(mnemonics.literal("Skip A&B")).isEmpty()
    assert not QKeySequence.mnemonic("Skip A&B").isEmpty()  # without it Qt would take B as a shortcut key


@pytest.mark.parametrize("source", ["A&B", "Würth & Co", "&", "x&&y"])
def test_the_skip_button_of_the_loading_window_draws_the_source_name_as_it_is(qtbot, source):
    dialog = ScanProgressDialog()
    qtbot.addWidget(dialog)

    dialog.set_skippable(source)

    assert QKeySequence.mnemonic(dialog.skip_button.text()).isEmpty()
    assert dialog.skip_button.text() == f"Skip {source.replace('&', '&&')}"
    dialog._on_skip_clicked()
    assert dialog.skip_button.text() == f"Skipping {source.replace('&', '&&')}..."
    dialog.set_skippable(source)  # a source already asked for keeps its Skipping text
    assert dialog.skip_button.text() == f"Skipping {source.replace('&', '&&')}..."
