"""User-facing Git texts never use Git jargon (Phase 22 UI contract, plain-language rule and Offscreen check 12).

The owner's rule has no exemptions: no text a user can read says HEAD, ref, work tree, origin, upstream,
token, staged, fast-forward, merge or credential. This test parses the modules that write the Commit-step
texts (and, plan by plan, the windows of Phase 22) and fails when a string constant of three or more words,
outside a docstring, holds one of those words. Later plans add their window modules to SCANNED.
"""

import ast
import re
from pathlib import Path

import pytest

from kicad_lib_manager import gittexts

BANNED = ("HEAD", "ref", "work tree", "origin", "upstream", "token", "staged", "fast-forward", "merge", "credential")

PACKAGE_DIR = Path(__file__).resolve().parents[1] / "kicad_lib_manager"

# The modules whose texts a user reads and that Phase 22 owns; each later plan adds its window here.
SCANNED = (
    "gittexts.py",
    "gitstate.py",
    "importer/commit_step.py",
    "importer/migration/precheck.py",
    "widgets/commit_panel.py",
    "widgets/commit_host.py",
    "widgets/commit_changes_dialog.py",
    "widgets/git_identity_dialog.py",
    "widgets/history_dialog.py",
    "widgets/undo_commit_page.py",
    "widgets/remote_dialog.py",
    "widgets/git_step_dialog.py",
    "gitconfig.py",
    "gitaddress.py",
    "gitsync.py",
    "gitundo.py",
    "importer/pending.py",
    "importer/usage.py",
    "importer/delete_part.py",
    "widgets/delete_part_dialog.py",
    "widgets/part_deleted_dialog.py",
    "importer/replace.py",
    "widgets/replace_box.py",
    # added in plan 22-22: the modules the phase touched whose texts a user reads (counts, the commit message, the import
    # window and its result, the preview, the applier's reasons, the tooltip rule, and the main window with its Git menu)
    "counts.py",
    "importer/commit_plan.py",
    "importer/applier.py",
    "widgets/import_dialog.py",
    "widgets/import_result.py",
    "widgets/preview_tree.py",
    "widgets/path_text.py",
    "main_window.py",
)

_MIN_WORDS = 3  # a path, a ref name or a code (`commit.refused`) is shorter and is never shown as a sentence
_PLACEHOLDER = "{}"


def _pattern(word: str) -> re.Pattern:
    """A whole word; HEAD matches only in capitals (a lower-case 'head' is an ordinary word), the others in any case."""
    flags = 0 if word == "HEAD" else re.IGNORECASE
    return re.compile(rf"(?<![\w-]){re.escape(word)}(?![\w-])", flags)


_PATTERNS = {word: _pattern(word) for word in BANNED}


def _docstring_nodes(tree: ast.AST) -> set[int]:
    """The ids of the string nodes that are docstrings: first statement of a module, class or function."""
    found: set[int] = set()
    scopes = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    for node in ast.walk(tree):
        if isinstance(node, scopes) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                found.add(id(first.value))
    return found


def _joined_text(node: ast.JoinedStr) -> str:
    """An f-string as one text, each expression as a placeholder, so a banned word between two pieces is seen."""
    return "".join(
        part.value if isinstance(part, ast.Constant) and isinstance(part.value, str) else _PLACEHOLDER
        for part in node.values
    )


def user_texts(path: Path) -> list[str]:
    """Every string constant of three or more words in the module, f-strings as a whole, docstrings left out."""
    tree = ast.parse(Path(path).read_text(encoding="utf-8"), filename=str(path))
    docstrings = _docstring_nodes(tree)
    inside_fstring = {id(part) for node in ast.walk(tree) if isinstance(node, ast.JoinedStr) for part in ast.walk(node)}
    texts: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            texts.append(_joined_text(node))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) in docstrings or id(node) in inside_fstring:
                continue
            texts.append(node.value)
    return [text for text in texts if len(text.split()) >= _MIN_WORDS]


def banned_in(text: str) -> list[str]:
    return [word for word, pattern in _PATTERNS.items() if pattern.search(text)]


def offences(path: Path) -> list[str]:
    return [f"{text!r} holds {', '.join(words)}" for text in user_texts(path) if (words := banned_in(text))]


def test_the_scan_finds_a_planted_word_and_ignores_a_docstring(tmp_path):
    planted = tmp_path / "planted.py"
    planted.write_text(
        '"""The HEAD of the module is only described here."""\n'
        "def shown(x):\n"
        '    """A docstring that says upstream and merge is not shown to a user."""\n'
        '    return f"Look at {x} the HEAD of Custom"\n'
        'PLAIN = "the HEAD of Custom"\n'
        'SPLIT = f"{1} (not in HEAD) {2}"\n'
        'SHORT = "HEAD ref"\n'
        'FINE = "Custom is on the old commit and nothing was switched"\n',
        encoding="utf-8",
    )

    found = offences(planted)

    assert len(found) == 3, found  # the f-string, the plain string and the split f-string; not the docstrings, not SHORT
    assert all("HEAD" in line for line in found)
    assert banned_in("Custom is on the old commit") == []
    assert banned_in("a refused commit and a merged branch") == []  # whole words only
    assert banned_in("the head of the list") == []  # HEAD is matched in capitals only
    assert banned_in("a Work Tree and an Origin") == ["work tree", "origin"]


def test_every_banned_word_is_matched_by_the_scan():
    for word in BANNED:
        assert banned_in(f"the {word} of Custom"), word


def test_scanned_modules_exist():
    assert len(SCANNED) == len(set(SCANNED))
    for name in SCANNED:
        assert (PACKAGE_DIR / name).is_file(), name


def test_shared_sentences_use_plain_words():
    """Every constant of gittexts.py, read from the file and as the value the app shows."""
    assert offences(PACKAGE_DIR / "gittexts.py") == []
    shown = [value for name, value in vars(gittexts).items() if name.isupper() and isinstance(value, str)]
    shown += [
        gittexts.too_old("2.25", "2.20.1"),
        gittexts.detached_refused("3f9a2c1"),
        gittexts.detached_offer("3f9a2c1", 2, True),
        gittexts.detached_offer("3f9a2c1", 1, False),
        gittexts.detached_behind("3f9a2c1"),
        gittexts.unfinished_timeout("3f9a2c1"),
        gittexts.unfinished_failure("3f9a2c1", 1),
        gittexts.unfinished_failure("3f9a2c1"),
        gittexts.not_pushed(None),
        gittexts.not_pushed(None, remote=True),
        gittexts.not_pushed(1),
        gittexts.not_pushed(2),
        gittexts.NOTHING_TO_SWITCH.format(branch="feature"),
    ]
    # the network sentences of plan 22-14, every failure in every step (the scan of the file finds the constants)
    for key in (
        gittexts.NOT_REACHABLE, gittexts.STALLED, gittexts.SIGN_IN, gittexts.NOT_FOUND, gittexts.IN_USE, gittexts.UNSUPPORTED,
        gittexts.OTHER_FAILURE, gittexts.TIMED_OUT,
    ):
        for step in (gittexts.STEP_CHECK, gittexts.STEP_PUSH, gittexts.STEP_PULL, gittexts.STEP_ADDRESS):
            shown.append(gittexts.network_failure(key, step, "github.com"))
    shown += [
        gittexts.no_sign_in_helper("github.com"), gittexts.not_made_from_custom("github.com"),
        gittexts.check_up_to_date("github.com"), gittexts.check_news("github.com", 2, 1), gittexts.check_news("h", 2, 0),
        gittexts.check_news("h", 0, 1), gittexts.check_empty("github.com", 2), gittexts.check_no_branch("github.com", "main", 2),
        gittexts.running_heading("check", "github.com"), gittexts.running_heading("push", "github.com", 2),
        gittexts.running_heading("pull", "github.com"), gittexts.contacting("github.com"),
        gittexts.STILL_WAITING.format(host="github.com"), gittexts.STEP_STOPPED.format(reason="x"),
        gittexts.REMOTE_UNREADABLE.format(reason="x"),
        # plan 22-28: what a Pull says about a file somebody saved meanwhile, and about files Git LFS keeps elsewhere
        *(sentence for make in (
            gittexts.undo_changed_later, gittexts.undo_uncommitted, gittexts.undo_hidden, gittexts.pull_hidden,
            gittexts.undo_waiting_for_a_commit, gittexts.undo_in_use,
            gittexts.undo_lfs, gittexts.undo_put_back_in_use, gittexts.undo_put_back_kept, gittexts.undo_halfway,
            gittexts.undo_kept_meanwhile,
        ) for sentence in (make(["a.kicad_sym"]), make(["a", "b", "c", "d"]))),
        gittexts.undo_changed_since("", ["a"]), gittexts.undo_still_used("a.kicad_mod", ["LM324N"], []),
        gittexts.undo_still_used("a.step", ["the footprint X"], []), gittexts.undo_still_used("a.step", [], ["Atomic_X"]),
        gittexts.commit_cut_off(["a.kicad_sym"], undo=True), gittexts.parts_no_longer_pass(1, ["LM324N"], after="undo"),
        gittexts.pull_lfs(["3DModels/big.step"]), gittexts.update_undone_kept(["a.kicad_sym"]),
        gittexts.changed_since_the_update("github.com", ["a.kicad_sym"]), gittexts.kept_meanwhile(["a.kicad_sym"]),
    ]
    assert len(shown) >= 20
    assert [text for text in shown if banned_in(text)] == []


def test_the_identity_sentence_is_the_one_of_the_contract():
    assert gittexts.IDENTITY_UNKNOWN == (
        "Git does not know your name and email, so it cannot sign the commit. "
        "Open Git > Git Name and Email... and set them, then try again."
    )
    # no advice to set an environment variable or to type a git command
    assert "GIT_" not in gittexts.IDENTITY_UNKNOWN and "user.name" not in gittexts.IDENTITY_UNKNOWN
    assert "git config" not in gittexts.IDENTITY_UNKNOWN


@pytest.mark.parametrize("name", ["importer/commit_step.py", "importer/migration/precheck.py", "widgets/commit_panel.py"])
def test_commit_step_texts_use_plain_words(name):
    assert name in SCANNED
    assert offences(PACKAGE_DIR / name) == []


@pytest.mark.parametrize("name", SCANNED)
def test_scanned_texts_use_plain_words(name):
    found = offences(PACKAGE_DIR / name)
    assert found == [], f"{name}: " + "; ".join(found)


def test_the_git_page_of_the_user_guide_uses_plain_words():
    """The guide page of the Git menu is text a user reads: it holds none of the banned words (plan 22-04)."""
    import html
    import re

    from kicad_lib_manager.widgets.help_dialog import HELP_PAGES

    text = html.unescape(re.sub(r"<[^>]+>", " ", HELP_PAGES["git"]))
    assert len(text.split()) > 150
    assert banned_in(text) == []


def test_every_page_of_the_user_guide_uses_plain_words():
    """Plan 22-22: the pages the phase touched (importing, library tree, library folder, migrating, shortcuts) and every other one."""
    import html
    import re

    from kicad_lib_manager.widgets.help_dialog import HELP_PAGES

    for key, page in HELP_PAGES.items():
        text = html.unescape(re.sub(r"<[^>]+>", " ", page))
        assert banned_in(text) == [], f"the page {key} holds {banned_in(text)}"


# The texts section 9b of the UI contract replaced. None may come back in a module, a help page, the README, CLAUDE.md, a
# packaging text or a collection template (a comment or a docstring may describe the old state: only shown text is scanned).
OLD_TEXTS = (
    "Also commit the Custom ref in the parent repo",
    "detached HEAD at",
    "Custom: detached HEAD",
    "is not a git work tree",
    "is in progress in Custom",
    "git did not report its version",
    "or newer is needed (found",
    "Nothing to install",
    "Not pushed —",
    "has no upstream",
    "git refused to switch Custom to main",
    "the parent repo is on a detached",
    "Custom has no main branch (neither main nor origin/main exists)",
    "Not committed: Custom is on a detached HEAD",
)


def _doc_files() -> list[Path]:
    root = PACKAGE_DIR.parent
    files = [root / "README.md", root / "CLAUDE.md"]
    files += sorted((root / "packaging").glob("*.md"))
    for folder in ("scripts/catalog/collection", "scripts/split/collection"):
        files += sorted((root / folder).glob("*.md"))
    return [path for path in files if path.is_file()]


def test_none_of_the_old_texts_of_section_9b_is_left_anywhere_a_user_reads():
    import html
    import re

    from kicad_lib_manager.widgets.help_dialog import HELP_PAGES

    found = []
    for path in sorted(PACKAGE_DIR.rglob("*.py")):
        for text in user_texts(path):
            found += [f"{path.name}: {old!r}" for old in OLD_TEXTS if old in text]
    for key, page in HELP_PAGES.items():
        plain = html.unescape(re.sub(r"<[^>]+>", " ", page))
        found += [f"help page {key}: {old!r}" for old in OLD_TEXTS if old in " ".join(plain.split())]
    for path in _doc_files():
        text = path.read_text(encoding="utf-8")
        found += [f"{path.name}: {old!r}" for old in OLD_TEXTS if old in text]
    assert found == []


def test_the_old_text_scan_does_see_a_planted_old_text(tmp_path):
    planted = tmp_path / "planted.py"
    planted.write_text('SHOWN = "Custom: detached HEAD at 3f9a2c1 and nothing else"\n', encoding="utf-8")
    found = [old for text in user_texts(planted) for old in OLD_TEXTS if old in text]
    assert "Custom: detached HEAD" in found and "detached HEAD at" in found
