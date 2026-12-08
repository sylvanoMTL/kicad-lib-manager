"""Git > History... on real git (Phase 22, plan 12, GIT-04): what each commit of Custom held.

The owner's hand test could not tell which parts a commit held. In the new-collection fixture LM358N_NOPB was committed
first and LM324N and MCP1703T-1202E_CB were imported later: History must show that the first commit held only the three
files of LM358N_NOPB. The reads behind it (`commit_log`, `commit_file_changes`) are checked on every commit shape: several
paragraphs and trailers, a merge, a name with an umlaut, a message in another encoding, a repository with no commit,
more than 500 commits and a commit of 1000 files. Every test builds a real git repository, so each is marked slow.
"""

import subprocess
from pathlib import Path

import pytest
from gitfixtures import GIT, commit_file, make_new_collection, write_atomic_part
from menu_helpers import menu_layout

from kicad_lib_manager import gitops, main_window
from kicad_lib_manager.collection import Source
from kicad_lib_manager.gitops import GitContext
from kicad_lib_manager.models import ScanResult
from kicad_lib_manager.widgets.history_dialog import HistoryDialog, time_text

pytestmark = pytest.mark.slow

AMP_LIB = "Atomic_Amplifier_Operational"
LM358N_FILES = {
    f"Custom/Symbols/{AMP_LIB}.kicad_sym",
    "Custom/Footprints/Atomic_Footprints.pretty/LM358N_NOPB.kicad_mod",
    "Custom/3DModels/LM358N_NOPB.step",
}


def ctx() -> GitContext:
    return GitContext(Path(GIT))


@pytest.fixture
def make_window(qtbot, monkeypatch, tmp_path, real_git_state):
    """A MainWindow on a collection built by make_new_collection; the scan and KiCad detection are replaced."""
    fp_dir = tmp_path / "kicad_fp"
    fp_dir.mkdir()
    config_base = tmp_path / "kicad_cfg"
    config_base.mkdir()
    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
    monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
    monkeypatch.setattr(main_window, "scan_all", lambda root, progress=None, kicad_fp_dir=None, **kwargs: ScanResult())
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", lambda repo_root, **kwargs: [])
    monkeypatch.setattr(main_window, "kicad_running", lambda: [])

    def make(**fixture_options):
        repos, root = make_new_collection(tmp_path / "scene", **fixture_options)
        window = main_window.MainWindow(root, Source.CHOSEN)
        qtbot.addWidget(window)
        qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        qtbot.waitUntil(lambda: window._git_state is not None, timeout=30000)
        return repos, root, window

    return make


def commit_as(repos, rel: str, data: bytes, message: str, name: str) -> str:
    """Commit one file under another author name (a `-c` setting for this one commit); returns the full id."""
    path = repos.custom / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    repos.git(repos.custom, "add", "--", rel)
    repos.git(repos.custom, "-c", f"user.name={name}", "commit", "-m", message, "--", rel)
    return repos.git(repos.custom, "rev-parse", "HEAD").strip()


def list_rows(dialog) -> list[tuple]:
    tree = dialog._tree
    return [
        (tree.topLevelItem(i).text(0), tree.topLevelItem(i).text(1), tree.topLevelItem(i).text(2))
        for i in range(tree.topLevelItemCount())
    ]


def file_rows(dialog) -> list[tuple]:
    files = dialog._files
    return [(files.topLevelItem(i).text(0), files.topLevelItem(i).text(1)) for i in range(files.topLevelItemCount())]


def wait_files(qtbot, dialog, count: int):
    qtbot.waitUntil(lambda: dialog._files.isVisibleTo(dialog) and dialog._files.topLevelItemCount() == count, timeout=30000)


# -- the owner's case, through the Git menu ---------------------------------------------------------------------------


def test_history_from_the_git_menu(qtbot, make_window):
    repos, _root, window = make_window()
    first = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    assert window._act_history.isEnabled()
    git_items = [path for path in menu_layout(window) if path.startswith("Git > ")]
    # Check Remote, Push, Pull and Remote... sit between Commit Changes... and History... since plans 22-14 to 22-17
    assert git_items[git_items.index("Git > History...") - 1] == "Git > ---"
    assert git_items[git_items.index("Git > History...") + 1] == "Git > Git Name and Email..."

    window._act_history.trigger()
    dialog = window._history_dialog
    assert dialog is not None
    qtbot.waitUntil(lambda: dialog.shown_state() == "list", timeout=30000)

    assert dialog.selected_sha() == first  # the newest commit is selected when the window opens
    assert list_rows(dialog)[0][1:] == ("Add LM358N_NOPB to Atomic_Amplifier_Operational", first[:7])
    wait_files(qtbot, dialog, 3)
    assert {path for _status, path in file_rows(dialog)} == LM358N_FILES  # the three files of LM358N_NOPB, nothing else
    assert {status for status, _path in file_rows(dialog)} == {"Added"}
    assert not any("LM324N" in path or "MCP1703T" in path for _status, path in file_rows(dialog))
    assert dialog._d_files_heading.text() == "Files changed (3)"
    assert dialog._branch_line.full_text() == "Commits on branch main"
    window.close()


# -- the two reads ------------------------------------------------------------------------------------------------------


def test_the_log_is_newest_first_and_keeps_every_paragraph_and_trailer(make_window):
    repos, _root, _window = make_window()
    message = "Add 2 parts, update 1\n\nSecond paragraph with <b>markup</b> & more.\n\nImport-Source: ultra-librarian\nImport-Part: LM324N"
    second = commit_as(repos, "notes.txt", b"one\n", message, "Alex Example")
    entries, more = gitops.commit_log(ctx(), repos.custom)

    assert more is False and len(entries) == 2
    assert entries[0].sha == second and entries[0].subject == "Add 2 parts, update 1"
    assert entries[0].body == "Second paragraph with <b>markup</b> & more.\n\nImport-Source: ultra-librarian\nImport-Part: LM324N"
    assert entries[0].author == "Alex Example"
    assert entries[1].subject == "Add LM358N_NOPB to Atomic_Amplifier_Operational"
    assert entries[0].time >= entries[1].time > 0


def test_a_name_with_an_umlaut_and_a_message_in_another_encoding_are_read_as_utf8(make_window, tmp_path):
    repos, _root, _window = make_window()
    commit_as(repos, "a.txt", b"x\n", "Schaltplan überarbeitet", "Jürgen Müller")
    latin = tmp_path / "latin1.txt"
    latin.write_bytes("Prüfung der Bauteile\n".encode("latin-1"))
    (repos.custom / "b.txt").write_bytes(b"y\n")
    repos.git(repos.custom, "add", "--", "b.txt")
    repos.git(repos.custom, "-c", "i18n.commitEncoding=ISO-8859-1", "commit", "-F", str(latin), "--", "b.txt")
    damaged = tmp_path / "damaged.txt"
    damaged.write_bytes(b"bad \xff byte\n")
    (repos.custom / "c.txt").write_bytes(b"z\n")
    repos.git(repos.custom, "add", "--", "c.txt")
    repos.git(repos.custom, "commit", "-F", str(damaged), "--", "c.txt")

    entries, _more = gitops.commit_log(ctx(), repos.custom)
    # damaged bytes never raise: git itself reads them as a Latin-1 letter or we replace them (the fake-runner test pins the latter)
    assert entries[0].subject in ("bad � byte", "bad ÿ byte")
    assert entries[1].subject == "Prüfung der Bauteile"  # re-encoded by git, so no mojibake
    assert entries[2].subject == "Schaltplan überarbeitet" and entries[2].author == "Jürgen Müller"


def test_a_merge_lists_the_files_it_brought_in(make_window):
    repos, _root, _window = make_window()
    repos.git(repos.custom, "switch", "-c", "side")
    commit_file(repos, repos.custom, "from_side.txt", b"s\n", "On the side branch")
    repos.git(repos.custom, "switch", "main")
    commit_file(repos, repos.custom, "from_main.txt", b"m\n", "On main")
    repos.git(repos.custom, "merge", "--no-ff", "side", "-m", "Merge the side branch")
    merge = repos.git(repos.custom, "rev-parse", "HEAD").strip()

    entries, _more = gitops.commit_log(ctx(), repos.custom)
    assert entries[0].sha == merge and entries[0].subject == "Merge the side branch"
    assert gitops.commit_file_changes(ctx(), repos.custom, merge) == [("Added", "from_side.txt")]  # against the first parent


def test_files_are_added_changed_or_removed(make_window):
    repos, _root, _window = make_window()
    commit_file(repos, repos.custom, "keep.txt", b"1\n", "Add one file")
    commit_file(repos, repos.custom, "gone.txt", b"1\n", "Add the one that goes")
    (repos.custom / "keep.txt").write_bytes(b"2\n")
    repos.git(repos.custom, "rm", "-q", "gone.txt")
    repos.git(repos.custom, "add", "--", "keep.txt")
    repos.git(repos.custom, "commit", "-m", "Change one, remove one")
    entries, _more = gitops.commit_log(ctx(), repos.custom)

    assert gitops.commit_file_changes(ctx(), repos.custom, entries[0].sha) == [("Removed", "gone.txt"), ("Changed", "keep.txt")]
    assert gitops.commit_file_changes(ctx(), repos.custom, entries[1].sha) == [("Added", "gone.txt")]


def test_a_removed_file_reads_as_removed(make_window):
    repos, _root, _window = make_window()
    commit_file(repos, repos.custom, "gone.txt", b"1\n", "Add it")
    repos.git(repos.custom, "rm", "-q", "gone.txt")
    repos.git(repos.custom, "commit", "-m", "Remove it")
    head = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    assert gitops.commit_file_changes(ctx(), repos.custom, head) == [("Removed", "gone.txt")]


def test_a_repository_without_commits_gives_an_empty_list_not_an_error(make_window):
    repos, _root, _window = make_window(commit_first=False)
    assert gitops.commit_log(ctx(), repos.custom) == ([], False)


# -- 500 commits, ties in the date, 1000 files ----------------------------------------------------------------------------


def scratch_collection(tmp_path, commits: int, *, files_in_last: int = 0) -> Path:
    """A collection root whose Custom holds `commits` commits made in one git process (fast-import), all with the same date.

    The last commit adds `files_in_last` files. Returns the collection root (Custom is inside it).
    """
    root = tmp_path / "bulk"
    custom = root / "Custom"
    custom.mkdir(parents=True)
    env = {"GIT_CONFIG_GLOBAL": str(tmp_path / "bulk_gitconfig"), "GIT_CONFIG_NOSYSTEM": "1", "PATH": __import__("os").environ["PATH"]}
    (tmp_path / "bulk_gitconfig").write_text("", encoding="utf-8")
    stream = bytearray()
    for n in range(commits):
        message = f"Commit {n}".encode()
        stream += b"commit refs/heads/main\ncommitter Ann Example <ann@example.com> 1700000000 +0000\n"
        stream += b"data %d\n%s\n" % (len(message), message)
        stream += b"M 100644 inline f.txt\ndata %d\n%s\n" % (len(str(n)), str(n).encode())
        if n == commits - 1:
            for index in range(files_in_last):
                stream += b"M 100644 inline Symbols/file%04d.txt\ndata 1\nx\n" % index
    for args, data in ((["init", "-q", "-b", "main"], None), (["fast-import", "--quiet"], bytes(stream))):
        run = subprocess.run([GIT, *args], cwd=custom, env=env, input=data, capture_output=True, timeout=120)
        assert run.returncode == 0, run.stderr
    return root


def test_501_commits_give_500_and_more_and_keep_gits_order_for_commits_with_one_date(tmp_path):
    root = scratch_collection(tmp_path, 505)
    entries, more = gitops.commit_log(ctx(), root / "Custom")
    assert len(entries) == 500 and more is True
    env = {"GIT_CONFIG_GLOBAL": str(tmp_path / "bulk_gitconfig"), "GIT_CONFIG_NOSYSTEM": "1", "PATH": __import__("os").environ["PATH"]}
    ordered = subprocess.run(
        [GIT, "log", "-n", "500", "--format=%H"], cwd=root / "Custom", env=env, capture_output=True, text=True, timeout=60
    ).stdout.split()
    assert [e.sha for e in entries] == ordered  # every commit has the same date: git's order, not a sort of ours
    assert [e.subject for e in entries[:3]] == ["Commit 504", "Commit 503", "Commit 502"]
    assert entries[0].time == 1700000000


def test_a_commit_of_1000_files_lists_them_all_in_path_order(tmp_path):
    root = scratch_collection(tmp_path, 2, files_in_last=1000)
    entries, _more = gitops.commit_log(ctx(), root / "Custom")
    changes = gitops.commit_file_changes(ctx(), root / "Custom", entries[0].sha)
    assert len(changes) == 1001  # the 1000 new files and f.txt, which changed
    paths = [path for _status, path in changes]
    assert paths == sorted(paths)
    assert {status for status, path in changes if path.startswith("Symbols/")} == {"Added"}


# -- the window on those repositories -----------------------------------------------------------------------------------------


def test_the_window_opens_at_once_on_500_commits_and_a_1000_file_commit_and_shows_the_caps(qtbot, tmp_path):
    root = scratch_collection(tmp_path, 505, files_in_last=1000)
    dialog = HistoryDialog(root)
    qtbot.addWidget(dialog)
    dialog.show()
    assert dialog.shown_state() == "loading"  # the read has not answered: nothing waited for it on the GUI thread
    qtbot.waitUntil(lambda: dialog.shown_state() == "list", timeout=60000)

    assert dialog._tree.topLevelItemCount() == 500
    assert dialog._cap_note.isVisibleTo(dialog) and dialog._cap_note.text() == "Showing the newest 500 commits."
    wait_files(qtbot, dialog, 201)  # 200 files and the `and 801 more` line
    assert file_rows(dialog)[-1] == ("", "and 801 more")
    assert dialog._d_files_heading.text() == "Files changed (1001)"
    assert dialog._files.verticalScrollBarPolicy().name == "ScrollBarAsNeeded"
    assert dialog._files.height() < 400  # six rows and a scroll bar, not 201 rows


def test_the_window_on_a_new_collection_with_no_commit_says_so(qtbot, make_window):
    repos, root, _window = make_window(commit_first=False)
    dialog = HistoryDialog(root)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitUntil(lambda: dialog.shown_state() == "empty", timeout=30000)
    assert dialog._branch_line.full_text() == "Commits on branch main (no commits yet)"
    assert not dialog._files.isVisibleTo(dialog)


def test_the_time_is_shown_in_local_time_to_the_minute():
    assert time_text(1700000000) == __import__("datetime").datetime.fromtimestamp(1700000000).strftime("%Y-%m-%d %H:%M")
    assert time_text(10**18) == "unknown date"


def test_two_commits_of_one_part_show_which_files_each_held(qtbot, make_window):
    """The owner's question after the second import: the later commit holds the later part's files, never LM358N_NOPB's."""
    repos, root, _window = make_window()
    later = write_atomic_part(repos.custom, AMP_LIB, "LM324N", others=("LM358N_NOPB",))
    repos.git(repos.custom, "add", "--", *later)
    repos.git(repos.custom, "commit", "-m", "Add LM324N", "--", *later)
    dialog = HistoryDialog(root)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitUntil(lambda: dialog.shown_state() == "list", timeout=30000)
    wait_files(qtbot, dialog, 3)
    assert {path for _s, path in file_rows(dialog)} == {
        f"Custom/Symbols/{AMP_LIB}.kicad_sym",
        "Custom/Footprints/Atomic_Footprints.pretty/LM324N.kicad_mod",
        "Custom/3DModels/LM324N.step",
    }
    assert {status for status, path in file_rows(dialog) if path.endswith(".kicad_sym")} == {"Changed"}
