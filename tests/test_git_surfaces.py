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
from PySide6.QtCore import Qt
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
    "widgets/replace_box.py", "widgets/preview_tree.py", "widgets/import_result.py", "widgets/undo_commit_page.py",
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
    "item.tip", "action.toolTip()",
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


# -- check 13, first half: every error sentence names a next step -----------------------------------------------------

# The phrases that count as a next step (UI-SPEC check 13). `try again` and `press ... again` count anywhere; the imperative
# verbs count only where a clause starts (the start, after a full stop, a colon, a semicolon, `then`, `or`, `first`), so
# `deleted`, `updated` or `checked` in the middle of a sentence are not mistaken for advice. The first thirteen entries are
# the contract's; the rest are the other plain ways the sentences of the phase say what to do.
NEXT_STEPS = (
    "try again", "press ... again", "Check", "Use Git >", "Open Git >", "Close", "Remove", "Create", "Update", "Reinstall",
    "Switch", "Enter", "Rescan",
    "Press Show", "Restart", "Repair", "Untick", "Choose", "Select", "Wait", "Finish or cancel", "Commit", "Delete", "Open",
    "Use", "Pull", "Push", "Try", "Press", "Save", "Combine", "Install", "Reopen", "Pick",
)
_VERBS = "|".join(re.escape(step.split()[0]) for step in NEXT_STEPS if "..." not in step and step != "try again")
_NEXT_STEP_RE = re.compile(
    rf"try again|press .{{0,40}} again|(?:^|[.:;)] |\b(?:then|or|first|and|to) |, )(?:{_VERBS})\b", re.IGNORECASE
)


def error_sentences() -> list[tuple[str, str]]:
    """The sentences of error and refusal level that Phase 22 can show, each built by the code that shows it."""
    from kicad_lib_manager import gittexts
    from kicad_lib_manager.importer import delete_part, replace

    out: list[tuple[str, str]] = []

    def add(name: str, text: str):
        out.append((name, text))

    for name in (
        "IDENTITY_UNKNOWN", "GIT_NOT_FOUND", "NOT_A_REPOSITORY", "UNFINISHED_STEP", "VERSION_UNKNOWN", "NO_MAIN_BRANCH",
        "NOT_ON_A_BRANCH_COMMIT", "MIGRATION_NOT_ON_A_BRANCH", "SWITCH_FAILED", "NO_REMOTE", "NO_COMMITS", "REMOTE_NOT_HTTPS",
        "REMOTE_HAS_SECRET", "REMOTE_TWO_ADDRESSES", "NOT_ON_A_BRANCH_SYNC", "GIT_NOT_STARTED", "PULL_FAILED_UNCHANGED",
        "PULL_UNDONE", "UPDATE_MOVED_ELSEWHERE", "PULL_NO_IDENTITY",
    ):
        add(f"gittexts.{name}", getattr(gittexts, name))
    add("gittexts.STEP_CRASHED", gittexts.STEP_CRASHED.format(reason="x"))
    add("gittexts.STEP_STOPPED", gittexts.STEP_STOPPED.format(reason="x"))
    add("gittexts.REMOTE_UNREADABLE", gittexts.REMOTE_UNREADABLE.format(reason="x"))
    add("gittexts.too_old", gittexts.too_old("2.32", "2.25"))
    add("gittexts.detached_refused", gittexts.detached_refused("3f9a2c1"))
    add("gittexts.detached_behind", gittexts.detached_behind("3f9a2c1"))
    add("gittexts.unfinished_timeout", gittexts.unfinished_timeout("3f9a2c1"))
    add("gittexts.unfinished_failure", gittexts.unfinished_failure("3f9a2c1", 1))
    add("gittexts.no_sign_in_helper", gittexts.no_sign_in_helper("github.com"))
    add("gittexts.not_made_from_custom", gittexts.not_made_from_custom("github.com"))
    add("gittexts.push_unknown", gittexts.push_unknown("github.com"))
    add("gittexts.push_cancelled_unknown", gittexts.push_cancelled_unknown("github.com"))
    add("gittexts.pull_uncommitted", gittexts.pull_uncommitted(["a.kicad_sym"]))
    add("gittexts.pull_hidden", gittexts.pull_hidden(["a.kicad_sym"]))
    add("gittexts.pull_in_use.one", gittexts.pull_in_use(["a.kicad_sym"]))
    add("gittexts.pull_in_use.many", gittexts.pull_in_use(["a.kicad_sym", "b.kicad_mod"]))
    add("gittexts.pull_same_file", gittexts.pull_same_file("github.com", ["a.kicad_sym"]))
    add("gittexts.pull_waiting_for_a_commit", gittexts.pull_waiting_for_a_commit(["a.kicad_sym"]))
    add("gittexts.update_undone_in_use.one", gittexts.update_undone_in_use(["a.kicad_sym"]))
    add("gittexts.update_undone_in_use.many", gittexts.update_undone_in_use(["a.kicad_sym", "b.kicad_mod"]))
    add("gittexts.update_halfway", gittexts.update_halfway(["a.kicad_sym"]))
    add("gittexts.update_undone_kept", gittexts.update_undone_kept(["a.kicad_sym"]))
    add("gittexts.changed_since_the_update", gittexts.changed_since_the_update("github.com", ["a.kicad_sym"]))
    add("gittexts.kept_meanwhile", gittexts.kept_meanwhile(["a.kicad_sym"]))
    add("gittexts.pull_lfs", gittexts.pull_lfs(["3DModels/big.step"]))
    add("gittexts.parts_no_longer_pass", gittexts.parts_no_longer_pass(2, ["LM324N", "LM358N"]))
    failures = (
        gittexts.NOT_REACHABLE, gittexts.STALLED, gittexts.SIGN_IN, gittexts.NOT_FOUND, gittexts.REJECTED_NEWS,
        gittexts.PRIVATE_EMAIL, gittexts.PROTECTED_BRANCH, gittexts.TOO_LARGE, gittexts.REJECTED_OTHER, gittexts.UNSUPPORTED,
        gittexts.IN_USE, gittexts.OTHER_FAILURE, gittexts.TIMED_OUT,
    )
    for key in failures:
        for step in (gittexts.STEP_CHECK, gittexts.STEP_PUSH, gittexts.STEP_PULL, gittexts.STEP_ADDRESS):
            if key == gittexts.SIGN_IN and step == gittexts.STEP_ADDRESS:
                continue  # Check Address asked for a sign-in: a warning that says what Git will do, not an error
            add(f"gittexts.network_failure({key}, {step})", gittexts.network_failure(key, step, "github.com", "main"))
    plan = _delete_plan()
    for module, label in ((delete_part, "delete_part"), (replace, "replace")):
        add(f"{label}.unreadable_text", module.unreadable_text("LM324N", "Atomic_Amplifier_Operational"))
        add(f"{label}.repeated_text", module.repeated_text("LM324N", "Atomic_Amplifier_Operational"))
        add(f"{label}.link_text", module.link_text("Custom/Footprints/F.pretty/F.kicad_mod"))
    add("delete_part.not_in_text", delete_part.not_in_text("LM324N", "Atomic_Amplifier_Operational"))
    add("delete_part.not_own_text", delete_part.not_own_text("ThirdParty/X/Y.kicad_sym"))
    add("delete_part.changed_text", delete_part.changed_text("Custom/Symbols/A.kicad_sym"))
    add("delete_part.base_of_text", delete_part.base_of_text("LM324N", ("LM324N_A", "LM324N_B"), "deleted"))
    add("delete_part.delete_failed_text", delete_part.delete_failed_text(plan, "a file is in use"))
    add("replace.failed_text", replace.failed_text("LM324N", "Atomic_Amplifier_Operational", "a file is in use", "backups/1"))
    add("replace.not_restored_text", replace.not_restored_text("LM324N", "Atomic_Amplifier_Operational", "backups/1"))
    for module, label in ((delete_part, "delete_part"), (replace, "replace")):
        for failed in (False, True):
            text = module.not_restored_text("LM324N", "Atomic_Amplifier_Operational", "backups/1", ("A.kicad_sym",), failed=failed)
            add(f"{label}.not_restored_text(kept, failed={failed})", text)
    add("replace.kept_unwritable_text", replace.kept_unwritable_text("LM324N", "Atomic_Amplifier_Operational"))
    add("replace.spelling_text", replace.spelling_text("LM324N", "TI"))
    add("replace.MPN_DIFFERS_TEXT", replace.MPN_DIFFERS_TEXT)
    return out


def _delete_plan():
    from deletefixtures import synthetic_plan

    return synthetic_plan()


@pytest.mark.parametrize(("name", "text"), error_sentences(), ids=lambda value: value if isinstance(value, str) and len(value) < 70 else "")
def test_every_error_sentence_names_a_next_step(name, text):
    assert _NEXT_STEP_RE.search(text), f"{name} says no next step: {text!r}"


def test_the_list_of_error_sentences_is_long_enough_to_mean_something():
    sentences = error_sentences()
    assert len(sentences) >= 90 and len({name for name, _ in sentences}) == len(sentences)


# -- check 13, second half: each failure shows on exactly one surface, and the log holds the same sentence --------------------

import threading  # noqa: E402  (the fakes below)
from dataclasses import dataclass, field  # noqa: E402
from typing import Callable  # noqa: E402

import test_commit_changes_dialog as cc_tests  # noqa: E402
import test_git_identity_dialog as id_tests  # noqa: E402
import test_history_dialog as hi_tests  # noqa: E402
import test_import_dialog_replace as rp_tests  # noqa: E402
import test_remote_dialog as rm_tests  # noqa: E402
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QPushButton  # noqa: E402

from kicad_lib_manager import gitsync, gittexts  # noqa: E402
from kicad_lib_manager.importer.commit_step import CommitOutcome  # noqa: E402
from kicad_lib_manager.models import Issue, Severity  # noqa: E402
from kicad_lib_manager.widgets import theme  # noqa: E402
from kicad_lib_manager.widgets.git_identity_dialog import GitIdentityDialog  # noqa: E402
from kicad_lib_manager.widgets.git_step_dialog import GitStepDialog, SyncCore  # noqa: E402
from kicad_lib_manager.widgets.history_dialog import HistoryDialog  # noqa: E402
from kicad_lib_manager.widgets.remote_dialog import RemoteDialog  # noqa: E402

GLYPHS = "✖✓⚠ "


def bare(text: str) -> str:
    """A shown line without its glyph: the log keeps the sentence only."""
    return text.lstrip(GLYPHS).strip()


def shown_texts(window: QWidget) -> list[str]:
    """Every text a user can read in the window: the visible labels, read-only boxes and buttons (never a tooltip)."""
    texts = []
    for widget in window.findChildren(QWidget):
        if not widget.isVisibleTo(window):
            continue
        if isinstance(widget, (QLabel, QPushButton)):
            texts.append(widget.text())
        elif isinstance(widget, QPlainTextEdit):
            texts.append(widget.toPlainText())
    return [text for text in texts if text]


@dataclass
class Seen:
    """What one failure left behind: the sentence, the window that may show it, and the log."""

    sentence: str
    window: QWidget | None = None
    logged: list[str] = field(default_factory=list)
    log_note: str = ""  # why the log is not read here (the main window logs it, and its own tests read it)


@dataclass(frozen=True)
class Failure:
    """One failure row of UI-SPEC section 10: its name, the window that owns it, where it must show, how to make it."""

    name: str
    window: str
    surface: str  # "window" (its own message area) or "dialog" (one box titled by the action)
    title: str  # the box title when the surface is a dialog
    run: Callable[..., Seen]


def _commit_refused(env) -> Seen:
    sentence = "Commit refused: Custom has changed since the list was read. Click Check again, then try again."
    outcome = CommitOutcome(issues=(Issue(Severity.ERROR, "commit.refused", sentence),))
    dialog = _commit_changes(env, cc_tests.Script([cc_tests.two_parts(env.tmp_path)], outcome=outcome))
    env.qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    env.qtbot.waitUntil(lambda: any(line.startswith("✖") for line in dialog._panel.outcome_lines()), timeout=10000)
    return Seen(sentence, dialog, [issue.text for issue in dialog.logged])


def _commit_crashed(env) -> Seen:
    script = cc_tests.Script([cc_tests.two_parts(env.tmp_path)])

    def crash(plan, message, bump_parent, **kwargs):
        raise RuntimeError("the disk went away")

    script.run_commit = crash
    dialog = _commit_changes(env, script)
    env.qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    env.qtbot.waitUntil(lambda: bool(dialog._panel.outcome_lines()), timeout=10000)
    sentence = gittexts.STEP_CRASHED.format(reason="RuntimeError: the disk went away")
    return Seen(sentence, dialog, [issue.text for issue in dialog.logged])


def _commit_changes(env, script) -> CommitChangesDialog:
    dialog = CommitChangesDialog(env.tmp_path, None, core=script.core())
    env.qtbot.addWidget(dialog)
    dialog.logged = []
    dialog.issues_logged.connect(lambda issues: dialog.logged.extend(issues))
    dialog.show()
    env.qtbot.waitUntil(lambda: dialog._panel.state() == "ready", timeout=10000)
    return dialog


def _identity_save_failed(env) -> Seen:
    script = id_tests.Script(write_result=Issue(Severity.ERROR, "gitconfig.write_failed", "could not lock config file"))
    dialog = GitIdentityDialog(env.tmp_path, core=script.core())
    env.qtbot.addWidget(dialog)
    dialog.logged = []
    dialog.issues_logged.connect(lambda issues: dialog.logged.extend(issues))
    dialog.show()
    env.qtbot.waitUntil(lambda: script.reads >= 1 and dialog._read_task is None, timeout=10000)
    id_tests.type_into(dialog._name, "Alex")
    id_tests.type_into(dialog._email, "alex@example.com")
    dialog._save_button.click()
    env.qtbot.waitUntil(lambda: dialog._result.isVisibleTo(dialog), timeout=10000)
    sentence = (
        "The name and email could not be saved: could not lock config file. Nothing was changed. "
        "Close any program that is using Custom, then press Save again."
    )
    return Seen(sentence, dialog, [issue.text for issue in dialog.logged])


def _remote_dialog(env, script) -> RemoteDialog:
    dialog = RemoteDialog(env.tmp_path, core=script.core())
    env.qtbot.addWidget(dialog)
    dialog.logged = []
    dialog.issues_logged.connect(lambda issues: dialog.logged.extend(issues))
    dialog.show()
    env.qtbot.waitUntil(lambda: script.reads >= 1 and dialog._read_task is None, timeout=10000)
    return dialog


def _remote_save_failed(env) -> Seen:
    script = rm_tests.Script(
        rm_tests.Remote(rm_tests.GOOD), set_result=Issue(Severity.ERROR, "gitconfig.write_failed", "could not lock config file")
    )
    dialog = _remote_dialog(env, script)
    rm_tests.type_into(dialog._address, rm_tests.OTHER)
    rm_tests.save(env.qtbot, dialog)
    sentence = (
        "The remote could not be saved: could not lock config file. Nothing was changed. "
        "Close any program that is using Custom, then press Save Remote again."
    )
    return Seen(sentence, dialog, [issue.text for issue in dialog.logged])


def _remote_not_found(env) -> Seen:
    outcome = gitsync.SyncOutcome(
        gittexts.NOT_FOUND, Severity.ERROR, gittexts.network_failure(gittexts.NOT_FOUND, gittexts.STEP_ADDRESS, "example.com"),
        "example.com",
    )
    script = rm_tests.Script(rm_tests.Remote(rm_tests.GOOD))
    script.online = outcome
    dialog = _remote_dialog(env, script)
    rm_tests.type_into(dialog._address, rm_tests.OTHER)
    rm_tests.press_check(env.qtbot, dialog)
    return Seen(outcome.text, dialog, [issue.text for issue in dialog.logged])


def _history_unreadable(env) -> Seen:
    script = hi_tests.Script(log_result=Issue(Severity.ERROR, "git.failed", "git log failed (git exit 128)\nfatal: bad object"))
    dialog = HistoryDialog(env.tmp_path, core=script.core())
    env.qtbot.addWidget(dialog)
    dialog.logged = []
    dialog.issues_logged.connect(lambda issues: dialog.logged.extend(issues))
    dialog.show()
    env.qtbot.waitUntil(lambda: dialog.shown_state() == "unreadable", timeout=10000)
    sentence = (
        "The history of Custom could not be read: git log failed (git exit 128) fatal: bad object. "
        "Close this window, make sure no other program is using Custom, then open History... again."
    )
    return Seen(sentence, dialog, [issue.text for issue in dialog.logged])


def _step_failed(env) -> Seen:
    outcome = gitsync.SyncOutcome(
        gittexts.NOT_REACHABLE, Severity.ERROR, gittexts.network_failure(gittexts.NOT_REACHABLE, "check", "example.com"),
        "example.com",
    )
    core = SyncCore(check_remote=lambda root, *, stop, on_step: outcome)
    dialog = GitStepDialog(env.tmp_path, "check", host="example.com", core=core)
    env.qtbot.addWidget(dialog)
    dialog.show()
    dialog.start()
    env.qtbot.waitUntil(lambda: dialog.outcome() is not None, timeout=10000)
    # the main window logs outcome.text at its level (MainWindow._on_sync_outcome; read in tests/test_git_menu.py)
    return Seen(outcome.text, dialog, [dialog.outcome().text], "the main window logs the outcome of the step")


def _delete_crashed(env) -> Seen:
    window = env.main_window()
    window._on_delete_crashed("LM324N", "boom", planning=True)
    sentence = "LM324N could not be deleted: the delete stopped unexpectedly (boom). Try Delete Part again after a Rescan."
    return Seen(sentence, None, env.log_lines(window))


def _delete_busy(env) -> Seen:
    window = env.main_window()
    window._scan_running = True
    try:
        window._request_delete_part(("Custom/Symbols/Atomic_Amplifier_Operational.kicad_sym", "LM324N"))
        tip = window._delete_refusal(("Custom/Symbols/Atomic_Amplifier_Operational.kicad_sym", "LM324N"))
    finally:
        window._scan_running = False
    return Seen(tip, None, env.log_lines(window))


def _replace_crashed(env) -> Seen:
    """The owner's case again: a replace whose job breaks. One dialog over the import window, no banner, one log line."""
    from dataclasses import replace as with_fields

    from kicad_lib_manager.widgets.import_dialog import ImportDialog

    layout = env.fixture("atomic_custom")
    folder = env.tmp_path / "downloads"
    wrong = rp_tests.package(folder, "wrong.zip")
    corrected = rp_tests.package(folder, "corrected.zip", units=2, footprint="SOIC-14", pads=("1", "2", "3", "4"), step=rp_tests.NEW_STEP)

    def open_dialog(path, core):
        dialog = ImportDialog(layout.repo_root, layout, core=core, backup_root=env.tmp_path / "backups")
        env.qtbot.addWidget(dialog)
        dialog.show()
        dialog.open_path(path)
        rp_tests.wait_current(env.qtbot, dialog)
        rp_tests.set_library(dialog, rp_tests.LIB)
        rp_tests.wait_current(env.qtbot, dialog)
        return dialog

    first = open_dialog(wrong, rp_tests.core_with())
    rp_tests.install(env.qtbot, first)
    first.accept()

    def broken(plan, *, backup_root=None, progress=None):
        raise RuntimeError("boom")

    dialog = open_dialog(corrected, with_fields(rp_tests.core_with(), apply_plan=broken))
    logged = rp_tests.logged_lines(dialog)
    rp_tests.tick_replace(env.qtbot, dialog)
    dialog._install_btn.click()
    env.qtbot.waitUntil(lambda: len(env.dialog_calls()) == 1, timeout=30000)
    rp_tests.wait_current(env.qtbot, dialog)
    sentence = env.dialog_calls()[0].lines[0]
    assert dialog._failure_banner.isHidden()  # the failure banner is suppressed: the dialog is the surface
    return Seen(sentence, dialog, [issue.text for issue in logged])


FAILURES = (
    Failure("commit refused", "Commit Changes", "window", "", _commit_refused),
    Failure("commit step crashed", "Commit Changes", "window", "", _commit_crashed),
    Failure("name and email not saved", "Git Name and Email", "window", "", _identity_save_failed),
    Failure("remote not saved", "Remote", "window", "", _remote_save_failed),
    Failure("check address: repository not found", "Remote", "window", "", _remote_not_found),
    Failure("history unreadable", "History", "window", "", _history_unreadable),
    Failure("check remote: not reachable", "Check Remote", "window", "", _step_failed),
    Failure("delete part: busy", "main window", "dialog", "Delete Part", _delete_busy),
    Failure("delete part: crashed", "main window", "dialog", "Delete Part", _delete_crashed),
    Failure("replace part: the job broke", "import window", "dialog", "Replace Part", _replace_crashed),
)


class Env:
    """What a failure needs to be made: the Qt bot, a scratch folder and a way to build the main window."""

    def __init__(self, qtbot, tmp_path, make_main, request, dialogs):
        self.qtbot, self.tmp_path, self._make_main, self._request, self._dialogs = qtbot, tmp_path, make_main, request, dialogs

    def fixture(self, name: str):
        """A fixture of the suite that only some failures need (the scratch collection of the importer tests)."""
        return self._request.getfixturevalue(name)

    def dialog_calls(self) -> list:
        return self._dialogs.calls

    def main_window(self):
        return self._make_main()

    @staticmethod
    def log_lines(window) -> list[str]:
        return [line.split("] ", 1)[-1] for line in window._log._text.toPlainText().splitlines()]


@pytest.fixture
def env(qtbot, tmp_path, monkeypatch, _no_git_state_read, request, dialogs):
    from deletefixtures import LIB, make_layout, part, write_files, write_library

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

    def make_main():
        layout = make_layout(tmp_path / "scene")
        write_library(layout, LIB, part("LM324N"), part("LM358N"))
        write_files(layout, "LM324N")
        write_files(layout, "LM358N")
        window = main_window.MainWindow(layout.repo_root, Source.CHOSEN)
        qtbot.addWidget(window)
        qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        qtbot.waitUntil(lambda: window._git_state_task is None, timeout=30000)
        return window

    return Env(qtbot, tmp_path, make_main, request, dialogs)


@pytest.mark.parametrize("failure", FAILURES, ids=lambda failure: failure.name)
def test_each_failure_shows_on_exactly_one_surface_and_the_log_holds_the_sentence(env, dialogs, failure):
    seen = failure.run(env)
    sentence = seen.sentence
    in_window = seen.window is not None and any(sentence in bare(text) or bare(text) == bare(sentence) for text in shown_texts(seen.window))
    in_dialog = any(sentence in line for call in dialogs.calls for line in call.lines)
    assert in_window != in_dialog, f"{failure.name}: window={in_window} dialog={in_dialog}"
    assert (in_window, in_dialog) == ((True, False) if failure.surface == "window" else (False, True))
    if failure.surface == "dialog":
        assert [call.title for call in dialogs.calls] == [failure.title] and len(dialogs.calls) == 1
    else:
        assert dialogs.calls == []
    assert sentence in [bare(line) for line in seen.logged], f"{failure.name}: the log does not hold the sentence"
    assert _NEXT_STEP_RE.search(sentence), f"{failure.name} says no next step: {sentence!r}"


def test_the_failures_cover_every_window_that_has_its_own_message_area_and_the_two_main_window_boxes():
    assert {failure.window for failure in FAILURES} >= {
        "Commit Changes", "Git Name and Email", "Remote", "History", "Check Remote", "main window", "import window",
    }
    assert len({failure.name for failure in FAILURES}) == len(FAILURES)


# -- check 14: each new window names its first focus and has at most one accent button -------------------------------------


@dataclass(frozen=True)
class WindowCase:
    """One window of Phase 22: how to open it with fakes, what has focus first and how many accent buttons it may carry."""

    name: str
    make: Callable[..., QWidget]
    first_focus: Callable[[QWidget], QWidget]  # the widget that holds the focus when the window opens
    first_focus_name: str  # the contract's name for it, for the failure message
    accents: int  # the accent buttons the window shows when it opens (never more than one)


def _w_commit_changes(env):
    return _commit_changes(env, cc_tests.Script([cc_tests.two_parts(env.tmp_path)]))


def _w_remote(env):
    return _remote_dialog(env, rm_tests.Script())


def _w_identity(env):
    script = id_tests.Script()
    dialog = GitIdentityDialog(env.tmp_path, core=script.core())
    env.qtbot.addWidget(dialog)
    dialog.show()
    env.qtbot.waitUntil(lambda: script.reads >= 1 and dialog._read_task is None, timeout=10000)
    return dialog


def _w_history(env):
    dialog = HistoryDialog(env.tmp_path, core=hi_tests.Script().core())
    env.qtbot.addWidget(dialog)
    dialog.show()
    env.qtbot.waitUntil(lambda: dialog.shown_state() == "list" and not dialog.is_busy(), timeout=10000)
    return dialog


def _w_step(env):
    gate = threading.Event()

    def check(root, *, stop, on_step):
        gate.wait(10)
        return gitsync.SyncOutcome(gittexts.CHECK_CANCELLED and gitsync.CANCELLED, Severity.INFO, "Cancelled.", "example.com")

    dialog = GitStepDialog(env.tmp_path, "check", host="example.com", core=SyncCore(check_remote=check))
    env.qtbot.addWidget(dialog)
    dialog.show()
    dialog.start()
    dialog.release = gate.set
    return dialog


def _w_delete_question(env):
    from deletefixtures import synthetic_plan

    from kicad_lib_manager.widgets.delete_part_dialog import DeletePartDialog

    dialog = DeletePartDialog(synthetic_plan())
    env.qtbot.addWidget(dialog)
    dialog.show()
    return dialog


def _w_part_deleted(env):
    import test_part_deleted_dialog as pd_tests

    from kicad_lib_manager.widgets.part_deleted_dialog import PartDeletedDialog

    dialog = PartDeletedDialog(pd_tests.real_result(env.tmp_path), None, core=pd_tests.fake_core())
    env.qtbot.addWidget(dialog)
    dialog.show()
    env.qtbot.waitUntil(lambda: dialog.commit_panel().state() == "ready", timeout=20000)
    return dialog


WINDOWS = (
    WindowCase("Commit Changes", _w_commit_changes, lambda w: w._tree, "the tree", 1),
    WindowCase("Remote", _w_remote, lambda w: w._address, "Web address", 0),
    WindowCase("Git Name and Email", _w_identity, lambda w: w._name, "Name", 0),
    WindowCase("History", _w_history, lambda w: w._tree, "the commit list", 0),
    WindowCase("Check Remote step", _w_step, lambda w: w._cancel_button, "Cancel", 0),
    WindowCase("Delete Part question", _w_delete_question, lambda w: w.keep_button(), "Keep Part", 0),
    WindowCase("Part Deleted", _w_part_deleted, lambda w: w.result_view().close_button, "Close", 1),
)


@pytest.mark.parametrize("case", WINDOWS, ids=lambda case: case.name)
def test_each_new_window_names_its_first_focus_and_has_at_most_one_accent_button(env, case):
    window = case.make(env)
    env.qtbot.wait(50)
    focus = window.focusWidget()
    assert focus is case.first_focus(window), f"{case.name}: the first focus is {focus!r}, the contract says {case.first_focus_name}"
    accent = [b for b in window.findChildren(QPushButton) if b.isVisibleTo(window) and b.styleSheet() == theme.PRIMARY_BUTTON_QSS]
    assert len(accent) <= 1, f"{case.name}: {[b.text() for b in accent]}"
    if hasattr(window, "release"):
        window.release()


@pytest.mark.parametrize("case", WINDOWS, ids=lambda case: case.name)
def test_enter_never_commits_deletes_replaces_or_removes_in_any_window_of_the_phase(env, case):
    """No button that writes, commits or deletes is the default button of its window, so Enter never presses it."""
    window = case.make(env)
    risky = [b for b in window.findChildren(QPushButton) if b.text() in ("Commit", "Delete Part", "Replace Part", "Remove Remote", "Push", "Pull")]
    assert all(not b.isDefault() and not b.autoDefault() for b in risky), [b.text() for b in risky if b.isDefault() or b.autoDefault()]
    if hasattr(window, "release"):
        window.release()


def test_the_table_of_windows_names_every_window_the_contract_lists():
    assert {case.name for case in WINDOWS} == {
        "Commit Changes", "Remote", "Git Name and Email", "History", "Check Remote step", "Delete Part question", "Part Deleted",
    }


# -- the pictures of the User Guide find the controls by their object names (plan 22-22) ----------------------------------

from PySide6.QtGui import QAction  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QAbstractButton, QAbstractItemView, QComboBox, QLineEdit, QProgressBar, QTextEdit,
)

_CONTROLS = (QAbstractButton, QComboBox, QLineEdit, QPlainTextEdit, QTextEdit, QAbstractItemView, QProgressBar)


@pytest.mark.parametrize("case", WINDOWS, ids=lambda case: case.name)
def test_every_control_of_the_new_windows_has_an_object_name_and_the_names_are_unique(env, case):
    window = case.make(env)
    env.qtbot.wait(50)
    shown = [w for w in window.findChildren(QWidget) if w.isVisibleTo(window)]
    unnamed = [type(w).__name__ + repr(getattr(w, "text", lambda: "")()[:24] if hasattr(w, "text") and callable(w.text) else "")
               for w in shown if isinstance(w, _CONTROLS) and not w.objectName() and not w.parent().objectName().startswith("qt_")]
    # the scroll bars, the viewports and the header of an item view are Qt's own parts of a control, not controls
    unnamed = [text for text in unnamed if not text.startswith(("QScrollBar", "QHeaderView", "QWidget"))]
    assert window.objectName(), f"{case.name}: the window has no object name"
    assert len([w for w in shown if isinstance(w, _CONTROLS)]) >= 2  # the scan sees the controls: a window of none would pass
    assert unnamed == [], f"{case.name}: controls without an object name: {unnamed}"
    names = [w.objectName() for w in [window, *window.findChildren(QWidget)] if w.objectName() and not w.objectName().startswith("qt_")]
    twice = sorted({name for name in names if names.count(name) > 1})
    assert twice == [], f"{case.name}: object names used twice: {twice}"
    if hasattr(window, "release"):
        window.release()


def test_every_menu_item_has_an_object_name_and_the_git_items_have_the_names_a_picture_expects(env):
    window = env.main_window()
    actions = []

    def walk(menu):
        for action in menu.actions():
            if action.isSeparator():
                continue
            actions.append(action)
            if action.menu() is not None and action.menu().objectName() != "menuRecentCollections":
                walk(action.menu())

    for bar_action in window.menuBar().actions():
        walk(bar_action.menu())
    assert len(actions) >= 30
    assert [a.text() for a in actions if not a.objectName()] == []
    names = [a.objectName() for a in actions]
    assert len(names) == len(set(names)), sorted({n for n in names if names.count(n) > 1})
    git = {a.objectName() for a in window.menuBar().actions()[2].menu().actions() if not a.isSeparator()}
    assert git == {
        "actCommitChanges", "actCheckRemote", "actPush", "actPull", "actRemote", "actHistory", "actGitIdentity",
    }
    assert [bar.menu().objectName() for bar in window.menuBar().actions()] == [
        "menuFile", "menuLibraries", "menuGit", "menuKiCad", "menuSettings", "menuHelp",
    ]
    assert window.findChild(QPushButton, "commitChangesButton") is not None
    assert isinstance(window.findChild(QAction, "actDeletePart"), QAction)
