"""The Git state read and the one rule list of the Git menu and the Commit Changes (n) button (Phase 22, plan 08).

menu_states is pure: every row of the enabled rules of UI-SPEC section 1 is a call with a fixed GitState and a busy
sentence, and the exact tip is compared word for word. read_git_state is tested with a fake runner, so no Git starts.
"""

import shutil
import subprocess
from pathlib import Path

import pytest
from collectionfixtures import make_collection

from kicad_lib_manager import gitops, gitstate
from kicad_lib_manager.catalog import gitnet
from kicad_lib_manager.gitops import GitContext
from kicad_lib_manager.gitstate import GitState, menu_states

CHECKED = (2, 49, 0)


def state(parts=1, other_files=0, **overrides) -> GitState:
    base = dict(git_found=True, version=CHECKED, is_repository=True, branch="main", no_commits=False)
    return GitState(**{**base, **overrides}, parts=parts, other_files=other_files)


def item(git_state, busy=None):
    return menu_states(git_state, busy=busy)[gitstate.COMMIT_CHANGES]


# -- the contract's table ------------------------------------------------------------------------------------------

CTRL = "(Ctrl+Shift+C)"


def test_an_enabled_item_says_how_many_parts_wait():
    assert item(state(2)).tip == f"2 parts in Custom are not committed. Review them and commit the ones you want {CTRL}."
    assert item(state(1)).tip == f"1 part in Custom is not committed. Review them and commit the ones you want {CTRL}."
    assert item(state(7, 3)).enabled
    assert item(state(2)).text == "&Commit Changes..."


def test_other_files_alone_have_their_own_tip():
    result = item(state(0, 4))
    assert result.enabled
    assert result.tip == f"Files in Custom are not committed. Review them and commit them {CTRL}."


def test_before_the_first_answer_and_after_an_unreadable_one_the_item_is_enabled_and_says_so():
    expected = f"Review what is not committed in Custom and commit it {CTRL}."
    assert item(None) == gitstate.ItemState("&Commit Changes...", True, expected)
    assert item(state(None, None)) == gitstate.ItemState("&Commit Changes...", True, expected)


def test_rule_1_git_missing():
    tip = (
        "Git was not found, so this needs Git for Windows. "
        "Install it from https://git-scm.com/download/win, then restart the app."
    )
    missing = GitState(False, None, False, None, False, None, None)
    assert item(missing) == gitstate.ItemState("&Commit Changes...", False, tip)
    assert item(missing, gitstate.BUSY_SCAN).tip == tip  # rule 1 wins over a busy rule


def test_rule_2_git_too_old():
    old = state(2, version=(2, 20, 1))
    assert item(old) == gitstate.ItemState(
        "&Commit Changes...", False, "This needs Git 2.25 or newer; Git 2.20.1 was found. Update Git for Windows."
    )
    assert item(state(2, version=(2, 25))).enabled  # the minimum itself is enough
    assert item(state(2, version=None)).enabled  # a version nobody could read is not a reason by itself


def test_rule_3_custom_is_not_a_repository():
    tip = (
        "Custom is not a Git repository, so there is nothing to handle here. "
        "Create a new collection (Settings > Library Folder > New Library Collection...) "
        "or open one whose Custom is set up for Git."
    )
    plain = GitState(True, CHECKED, False, None, False, None, None)
    assert item(plain) == gitstate.ItemState("&Commit Changes...", False, tip)
    assert item(plain, gitstate.BUSY_IMPORT).tip == tip  # rule 3 wins over a busy rule


@pytest.mark.parametrize(
    "busy",
    [
        "Wait for the scan to finish.",
        "Close the import window first.",
        "Close the migration window first.",
        "Wait for the library catalog to finish.",
    ],
    ids=["scan", "import", "migration", "catalog"],
)
def test_rules_4_to_7_busy(busy):
    assert item(state(2), busy) == gitstate.ItemState("&Commit Changes...", False, busy)
    assert item(None, busy).tip == busy and not item(None, busy).enabled
    # a busy window wins over "nothing to commit": the item says why it waits, not that it is empty
    assert item(state(0, 0), busy).tip == busy


def test_the_busy_constants_are_the_contract_sentences():
    assert gitstate.BUSY_SCAN == "Wait for the scan to finish."
    assert gitstate.BUSY_IMPORT == "Close the import window first."
    assert gitstate.BUSY_MIGRATION == "Close the migration window first."
    assert gitstate.BUSY_CATALOG == "Wait for the library catalog to finish."


def test_rule_8_nothing_to_commit_is_known():
    assert item(state(0, 0)) == gitstate.ItemState(
        "&Commit Changes...", False, "Nothing to commit: every file in Custom is already committed."
    )


def test_nothing_to_commit_but_custom_on_no_branch_keeps_the_way_to_switch_open():
    """22-REVIEW-3 WR-05: Push, Pull and the undo send the user to this window, which offers Switch to main."""
    detached = GitState(True, CHECKED, True, None, False, 0, 0)
    assert item(detached) == gitstate.ItemState("&Commit Changes...", True, gitstate.NO_BRANCH_TIP)
    assert item(detached, gitstate.BUSY_SCAN).tip == gitstate.BUSY_SCAN
    assert not gitstate.commit_button_shown(detached)  # nothing waits: no reminder


def test_the_first_failing_rule_wins_in_order():
    everything = GitState(False, (2, 1), False, None, False, 0, 0)
    assert item(everything, gitstate.BUSY_SCAN).tip == gitstate.GIT_MISSING_TIP
    old_and_plain = GitState(True, (2, 1), False, None, False, 0, 0)
    assert item(old_and_plain, gitstate.BUSY_SCAN).tip.startswith("This needs Git 2.25")
    plain_and_empty = GitState(True, CHECKED, False, None, False, 0, 0)
    assert item(plain_and_empty, gitstate.BUSY_SCAN).tip == gitstate.NOT_A_REPOSITORY_TIP
    assert item(state(0, 0), gitstate.BUSY_SCAN).tip == gitstate.BUSY_SCAN
    assert item(state(0, 0)).tip == gitstate.NOTHING_TO_COMMIT_TIP


def test_menu_states_has_one_key_per_item_so_a_later_plan_adds_its_own():
    assert set(menu_states(state(1))) == {
        "commit_changes", "check_remote", "push", "pull", "remote", "history", "git_identity", "delete_part",
    }


# -- Git > History...: rules 1 to 3 only (plan 22-12) ---------------------------------------------------------------


def history(given, busy=None):
    return menu_states(given, busy=busy)[gitstate.HISTORY]


def test_the_history_item_is_enabled_with_its_tip_before_any_answer_and_for_every_ready_custom():
    expected = gitstate.ItemState("&History...", True, "Look at the commits of Custom, and undo one if you need to.")
    assert history(None) == expected
    assert history(state(1)) == expected
    assert history(state(0, 0)) == expected  # nothing to commit does not matter: the history of a clean Custom is there to read
    assert history(GitState(True, CHECKED, True, "main", True, 0, 0)) == expected  # no commit yet: the window says so itself


def test_the_history_item_follows_rules_1_to_3_in_order():
    assert history(GitState(False, None, False, None, False, None, None)).tip == gitstate.GIT_MISSING_TIP
    assert history(GitState(True, (2, 1), True, "main", False, 0, 0)).tip.startswith("This needs Git 2.25")
    refused = history(GitState(True, CHECKED, False, None, False, 0, 0))
    assert (refused.enabled, refused.tip) == (False, gitstate.NOT_A_REPOSITORY_TIP)


@pytest.mark.parametrize("busy", [gitstate.BUSY_SCAN, gitstate.BUSY_IMPORT, gitstate.BUSY_MIGRATION, gitstate.BUSY_CATALOG])
def test_the_history_item_has_no_busy_rule(busy):
    assert history(state(1), busy).enabled
    assert history(state(1), busy).tip == gitstate.HISTORY_TIP


# -- Git > Git Name and Email...: rules 1 to 3 only (plan 22-10) ---------------------------------------------------


def identity(given, busy=None):
    return menu_states(given, busy=busy)[gitstate.GIT_IDENTITY]


def test_the_identity_item_is_enabled_with_its_tip_before_any_answer_and_for_a_ready_custom():
    expected = gitstate.ItemState("Git &Name and Email...", True, "See and set the name and email Git puts on your commits.")
    assert identity(None) == expected
    assert identity(state(1)) == expected
    assert identity(state(0, 0)) == expected  # nothing to commit does not matter to it


def test_the_identity_item_follows_rules_1_to_3_in_order():
    assert identity(GitState(False, None, False, None, False, None, None)).tip == gitstate.GIT_MISSING_TIP
    assert identity(GitState(True, (2, 1), True, "main", False, 0, 0)).tip.startswith("This needs Git 2.25")
    refused = identity(GitState(True, CHECKED, False, None, False, 0, 0))
    assert (refused.enabled, refused.tip) == (False, gitstate.NOT_A_REPOSITORY_TIP)


@pytest.mark.parametrize("busy", [gitstate.BUSY_SCAN, gitstate.BUSY_IMPORT, gitstate.BUSY_MIGRATION, gitstate.BUSY_CATALOG])
def test_the_identity_item_has_no_busy_rule(busy):
    assert identity(state(1), busy).enabled
    assert identity(state(1), busy).tip == gitstate.IDENTITY_TIP


# -- the button's text and when it shows -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("given", "shown", "text"),
    [
        (None, False, "Commit Changes"),
        (state(3), True, "Commit Changes (3)"),
        (state(1), True, "Commit Changes (1)"),
        (state(0, 2), True, "Commit Changes"),
        (state(0, 0), False, "Commit Changes"),
        (state(None, None), False, "Commit Changes"),
        (GitState(False, None, False, None, False, None, None), False, "Commit Changes"),
        (GitState(True, CHECKED, False, None, False, None, None), False, "Commit Changes"),
    ],
)
def test_button_text_and_visibility(given, shown, text):
    assert gitstate.commit_button_shown(given) is shown
    assert gitstate.commit_button_text(given) == text


# -- the minimums ---------------------------------------------------------------------------------------------------


def test_the_network_minimum_equals_the_catalogs_and_the_local_one_the_commit_paths():
    assert gitstate.NET_MIN_GIT == gitnet.MIN_NET_GIT
    assert gitstate.LOCAL_MIN_GIT == gitops.MIN_GIT_VERSION == (2, 25)


# -- read_git_state with a fake runner -------------------------------------------------------------------------------


def fake_git(
    root: Path, *, version="git version 2.49.0.windows.1", toplevel=None, head="abc1234", status="", crash=False, remote_url=None
):
    """A GitContext whose runner answers like git does for the calls read_git_state makes; returns it with its calls."""
    calls: list[list[str]] = []
    custom = root / "Custom"

    def runner(argv, **kwargs):
        calls.append(list(argv))
        if crash:
            raise RuntimeError("the runner broke")
        if argv[5] == "config":  # the remote of Custom is read from its local settings (gitconfig, plan 22-13)
            if remote_url and argv[-1] == "remote.origin.url":
                return subprocess.CompletedProcess(argv, 0, stdout=f"{remote_url}\n".encode("utf-8"), stderr=b"")
            return subprocess.CompletedProcess(argv, 1, stdout=b"", stderr=b"")
        sub = argv[6] if len(argv) > 6 else ""
        out, code = "", 0
        if sub == "--version":
            out = version
        elif sub == "rev-parse" and "--show-toplevel" in argv:
            out = str(custom if toplevel is None else toplevel)
        elif sub == "rev-parse" and "--git-path" in argv:
            out = str(root / "nowhere" / "marker")
        elif sub == "rev-parse" and "--verify" in argv:
            out, code = (head, 0) if head else ("", 1)
        elif sub == "symbolic-ref":
            out = "main"
        elif sub == "status":
            out = status
        return subprocess.CompletedProcess(argv, code, stdout=out.encode("utf-8"), stderr=b"")

    return GitContext(Path("git"), runner), calls


def test_read_a_clean_custom(tmp_path):
    root = make_collection(tmp_path / "lib")
    ctx, calls = fake_git(root)
    assert gitstate.read_git_state(root, git=ctx) == GitState(True, (2, 49, 0), True, "main", False, 0, 0)
    assert {argv[6] for argv in calls if argv[5] != "config"} <= {"--version", "rev-parse", "symbolic-ref", "status", "cat-file"}
    # the one other command is the read of the remote's settings: local only, never a network command
    assert {argv[5] for argv in calls if argv[5] == "config"} == {"config"}
    assert not any(argv[5] in ("fetch", "push", "pull", "ls-remote", "clone") for argv in calls)


def test_read_a_custom_with_a_file_waiting(tmp_path):
    root = make_collection(tmp_path / "lib")
    ctx, _ = fake_git(root, status="?? Notes.txt\0")
    got = gitstate.read_git_state(root, git=ctx)
    assert (got.parts, got.other_files) == (0, 1)


def test_read_a_new_repository_without_commits(tmp_path):
    root = make_collection(tmp_path / "lib")
    ctx, _ = fake_git(root, head="")
    got = gitstate.read_git_state(root, git=ctx)
    assert got.no_commits and got.is_repository and got.branch == "main"


def test_read_custom_inside_a_parent_repository_is_not_its_own(tmp_path):
    root = make_collection(tmp_path / "lib")
    ctx, calls = fake_git(root, toplevel=root)
    got = gitstate.read_git_state(root, git=ctx)
    assert got == GitState(True, (2, 49, 0), False, None, False, None, None)
    assert not any(argv[6] == "status" for argv in calls)  # nothing is counted in a repository that is not Custom's


def test_read_without_git(tmp_path, monkeypatch):
    root = make_collection(tmp_path / "lib")
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert gitstate.read_git_state(root) == GitState(False, None, False, None, False, None, None)


def test_read_an_unfinished_step_is_found_but_not_counted(tmp_path):
    root = make_collection(tmp_path / "lib")
    ctx, _ = fake_git(root, status="UU Symbols/Atomic_X.kicad_sym\0")
    got = gitstate.read_git_state(root, git=ctx)
    assert got.is_repository and (got.parts, got.other_files) == (None, None)


def test_read_never_raises(tmp_path):
    root = make_collection(tmp_path / "lib")
    ctx, _ = fake_git(root, crash=True)
    assert gitstate.read_git_state(root, git=ctx) is None  # "could not be read" is no answer (22-REVIEW-UI WR-06)


@pytest.mark.parametrize("failure", [subprocess.TimeoutExpired(["git"], 30), OSError("no memory")])
def test_a_git_call_without_an_answer_never_reads_as_no(tmp_path, failure):
    """A time limit is neither "no repository", "no branch", "no commit" nor "no remote" (22-REVIEW-UI WR-06)."""
    root = make_collection(tmp_path / "lib")
    ctx, calls = fake_git(root, remote_url="https://example.com/owner/repository.git")
    good = gitstate.read_git_state(root, git=ctx)
    assert good.is_repository and good.remote == "example.com/owner/repository" and good.remote_known
    questions = [list(argv) for argv in calls]
    seen = {"none": 0, "part": 0}
    for broken in range(len(questions)):
        count = iter(range(len(questions) + 20))

        def runner(argv, **kwargs):
            if next(count) == broken:
                raise failure
            return ctx.runner(argv, **kwargs)

        got = gitstate.read_git_state(root, git=gitops.GitContext(ctx.exe, runner))
        if got is None:
            seen["none"] += 1
            continue
        seen["part"] += 1
        # what it does answer is right, and what it could not read says so
        assert got.is_repository and got.branch == good.branch and got.no_commits is good.no_commits
        assert got.parts in (None, good.parts) and (got.parts is None or got.remote_known is False)
        assert got.remote == good.remote or (got.remote is None and not got.remote_known)
        assert gitstate.keep_known(good, got) == good
    assert seen["none"] >= 4 and seen["part"] >= 2


def test_keep_known_takes_every_real_answer_and_keeps_only_what_was_not_read():
    old = GitState(True, (2, 49, 0), True, "main", False, 2, 1, "example.com/a/b", "example.com")
    clean = GitState(True, (2, 49, 0), True, "main", False, 0, 0)
    gone = GitState(True, (2, 49, 0), False, None, False, None, None)
    assert gitstate.keep_known(old, clean) is clean and gitstate.keep_known(old, gone) is gone
    assert gitstate.keep_known(old, None) is None and gitstate.keep_known(None, clean) is clean
    not_counted = GitState(True, (2, 49, 0), True, "other", False, None, None, "example.com/a/c", "example.com")
    kept = gitstate.keep_known(old, not_counted)
    assert (kept.parts, kept.other_files, kept.branch, kept.remote) == (2, 1, "other", "example.com/a/c")
    assert gitstate.keep_known(gone, not_counted) is not_counted


def test_a_remote_that_is_not_known_never_says_that_none_is_set():
    unknown = GitState(True, (2, 49, 0), True, "main", False, 0, 0, remote_known=False)
    for item in (gitstate.check_remote_state(unknown), gitstate.push_state(unknown), gitstate.pull_state(unknown)):
        assert item.enabled and item.tip != gitstate.NO_REMOTE_TIP


def test_the_read_takes_no_optional_lock(tmp_path, monkeypatch):
    """A background read must never make a git command the user runs at that moment fail on index.lock.

    Every call of the read carries GIT_OPTIONAL_LOCKS=0 (the status call refreshes the index only with an optional lock),
    whatever the user's own environment says, and no other GIT_ variable of it.
    """
    monkeypatch.setenv("GIT_OPTIONAL_LOCKS", "1")
    monkeypatch.setenv("GIT_INDEX_FILE", "somewhere")
    root = make_collection(tmp_path / "lib")
    envs: list[dict] = []
    ctx, _ = fake_git(root, status="?? Notes.txt\0")
    inner = ctx.runner

    def spy(argv, **kwargs):
        envs.append(dict(kwargs["env"]))
        return inner(argv, **kwargs)

    gitstate.read_git_state(root, git=GitContext(ctx.exe, spy))
    assert envs and all(env["GIT_OPTIONAL_LOCKS"] == "0" for env in envs)
    assert all("GIT_INDEX_FILE" not in env for env in envs)


# -- Git > Remote...: rules 1 to 3 only (plan 22-13) ----------------------------------------------------------------


def remote_item(given, busy=None):
    return menu_states(given, busy=busy)[gitstate.REMOTE]


def test_the_remote_item_without_a_remote_offers_to_set_one_up():
    expected = gitstate.ItemState(
        "&Remote...", True, "Set up a copy of Custom on GitHub, so your parts are saved off this computer."
    )
    assert remote_item(None) == expected  # before the first answer
    assert remote_item(state(1)) == expected
    assert remote_item(state(0, 0)) == expected


def test_the_remote_item_with_a_remote_names_it_in_its_tip():
    got = remote_item(state(1, remote="github.com/owner/repository", remote_host="github.com"))
    assert got == gitstate.ItemState(
        "&Remote...", True, "Custom is linked to github.com/owner/repository. Change or remove the link."
    )


def test_the_remote_item_follows_rules_1_to_3_in_order():
    assert remote_item(GitState(False, None, False, None, False, None, None)).tip == gitstate.GIT_MISSING_TIP
    assert remote_item(GitState(True, (2, 1), True, "main", False, 0, 0)).tip.startswith("This needs Git 2.25")
    refused = remote_item(GitState(True, CHECKED, False, None, False, 0, 0))
    assert (refused.enabled, refused.tip) == (False, gitstate.NOT_A_REPOSITORY_TIP)


@pytest.mark.parametrize("busy", [gitstate.BUSY_SCAN, gitstate.BUSY_IMPORT, gitstate.BUSY_MIGRATION, gitstate.BUSY_CATALOG])
def test_the_remote_item_has_no_busy_rule(busy):
    assert remote_item(state(1), busy).enabled
    assert remote_item(state(1), busy).tip == gitstate.REMOTE_NONE_TIP


def test_read_the_remote_of_custom_as_it_may_be_shown(tmp_path):
    root = make_collection(tmp_path / "lib")
    ctx, _ = fake_git(root, remote_url="https://user:sample-word@example.com/owner/repository.git")
    got = gitstate.read_git_state(root, git=ctx)
    assert (got.remote, got.remote_host) == ("example.com/owner/repository", "example.com")
    assert "sample-word" not in repr(got)
    assert gitstate.read_git_state(root, git=fake_git(root)[0]).remote is None


def test_a_remote_that_is_not_an_https_address_is_still_a_remote(tmp_path):
    root = make_collection(tmp_path / "lib")
    ctx, _ = fake_git(root, remote_url="git@example.com:owner/repository.git")
    got = gitstate.read_git_state(root, git=ctx)
    assert got.remote == "git@example.com:owner/repository" and got.remote_host is None


# -- Git > Check Remote: rules 1 to 3 with the network Git, then rule 9 (plan 22-14) -------------------------------------


def check_item(given, busy=None):
    return menu_states(given, busy=busy)[gitstate.CHECK_REMOTE]


def with_remote(**overrides):
    return state(1, remote="github.com/owner/repository", remote_host="github.com", **overrides)


def test_check_remote_with_a_remote_says_it_asks_the_host_and_changes_nothing():
    got = check_item(with_remote())
    assert got == gitstate.ItemState("Chec&k Remote", True, "Ask github.com what is waiting. Nothing is sent or changed here.")


def test_check_remote_before_the_first_answer_is_enabled_and_names_no_host():
    assert check_item(None) == gitstate.ItemState(
        "Chec&k Remote", True, "Ask the remote what is waiting. Nothing is sent or changed here."
    )


def test_check_remote_rule_9_no_remote():
    got = check_item(state(1))
    assert (got.enabled, got.tip) == (False, "No remote is set. Use Git > Remote... to add one.")


def test_check_remote_follows_rules_1_to_3_in_order_and_needs_the_newer_git():
    assert check_item(GitState(False, None, False, None, False, None, None)).tip == gitstate.GIT_MISSING_TIP
    old = check_item(with_remote(version=(2, 31, 1)))
    assert (old.enabled, old.tip) == (False, "This needs Git 2.32 or newer; Git 2.31.1 was found. Update Git for Windows.")
    assert check_item(with_remote(version=(2, 32))).enabled  # the minimum itself is enough
    refused = check_item(GitState(True, CHECKED, False, None, False, 0, 0, "github.com/o/r", "github.com"))
    assert (refused.enabled, refused.tip) == (False, gitstate.NOT_A_REPOSITORY_TIP)
    # rules 1 to 3 win over rule 9
    assert check_item(GitState(False, None, False, None, False, None, None)).tip != gitstate.NO_REMOTE_TIP


@pytest.mark.parametrize("busy", [gitstate.BUSY_SCAN, gitstate.BUSY_IMPORT, gitstate.BUSY_MIGRATION, gitstate.BUSY_CATALOG])
def test_check_remote_has_no_busy_rule(busy):
    assert check_item(with_remote(), busy).enabled


def test_a_stored_address_that_is_not_https_keeps_the_item_enabled_and_the_step_says_why():
    got = check_item(state(1, remote="github.com:owner/repository", remote_host=None))
    assert got.enabled and got.tip == "Ask the remote what is waiting. Nothing is sent or changed here."


def test_the_net_minimum_is_the_one_of_the_catalog():
    from kicad_lib_manager.catalog import gitnet

    assert gitstate.NET_MIN_GIT == gitnet.MIN_NET_GIT


def test_sync_counts_is_a_frozen_value():
    counts = gitstate.SyncCounts("github.com", "main", "a" * 40, 2, 1)
    assert (counts.host, counts.branch, counts.ahead, counts.behind) == ("github.com", "main", 2, 1)
    with pytest.raises(Exception):
        counts.ahead = 3  # type: ignore[misc]


def test_the_state_read_never_reaches_the_remote_and_gitstate_cannot_import_the_network_module():
    import ast

    tree = ast.parse(Path(gitstate.__file__).read_text(encoding="utf-8"))
    imported = {
        alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.level for alias in node.names
    } | {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.level and node.module}
    assert "gitsync" not in imported


# -- Git > Push: rules 1 to 3, 9, 10 and 11, and the texts a check gives it (plan 22-15) ---------------------------------


def push_item(given, counts=None, busy=None):
    return menu_states(given, busy=busy, counts=counts)[gitstate.PUSH]


def counts_of(ahead, behind, branch="main", host="github.com"):
    return gitstate.SyncCounts(host, branch, "a" * 40, ahead, behind)


def test_push_before_any_check_is_plain_and_enabled_with_the_sign_in_tip():
    tip = "Send your commits to github.com. If GitHub asks you to sign in, a browser window opens."
    assert push_item(with_remote()) == gitstate.ItemState("&Push", True, tip)
    assert push_item(None).tip == tip.replace("github.com", "the remote")  # before the first answer of Git
    assert push_item(with_remote(), None).text == "&Push"


@pytest.mark.parametrize(
    ("ahead", "text", "tip"),
    [
        (2, "&Push (2 commits)", "Send your 2 new commits to github.com."),
        (1, "&Push (1 commit)", "Send your 1 new commit to github.com."),
        (1204, "&Push (1204 commits)", "Send your 1204 new commits to github.com."),
    ],
)
def test_push_after_a_check_with_commits_to_send_names_how_many(ahead, text, tip):
    assert push_item(with_remote(), counts_of(ahead, 0)) == gitstate.ItemState(text, True, tip)


def test_push_is_disabled_with_the_pull_first_tip_when_both_sides_have_news():
    got = push_item(with_remote(), counts_of(2, 1))
    assert got == gitstate.ItemState(
        "&Push (2 commits)", False, "github.com has commits you do not have yet. Pull first, then push."
    )


@pytest.mark.parametrize("behind", [0, 1])
def test_push_is_plain_and_disabled_when_a_check_found_nothing_to_send(behind):
    got = push_item(with_remote(), counts_of(0, behind))
    assert got == gitstate.ItemState("&Push", False, "Nothing to push: github.com has all your commits.")


def test_push_follows_rules_1_to_3_then_9_then_10_in_order():
    assert push_item(GitState(False, None, False, None, False, None, None)).tip == gitstate.GIT_MISSING_TIP
    old = push_item(with_remote(version=(2, 31, 1)))
    assert (old.enabled, old.tip) == (False, "This needs Git 2.32 or newer; Git 2.31.1 was found. Update Git for Windows.")
    assert push_item(with_remote(version=(2, 32))).enabled
    refused = push_item(GitState(True, CHECKED, False, None, False, 0, 0, "github.com/o/r", "github.com"))
    assert refused.tip == gitstate.NOT_A_REPOSITORY_TIP
    none = push_item(state(1))  # rule 9
    assert (none.enabled, none.tip) == (False, "No remote is set. Use Git > Remote... to add one.")
    empty = push_item(with_remote(no_commits=True))  # rule 10
    assert (empty.enabled, empty.text, empty.tip) == (False, "&Push", "Custom has no commits yet. Commit your parts first.")
    # an older answer never beats a rule: 9 and 10 win over a kept count
    assert not push_item(state(1), counts_of(3, 0)).enabled
    assert push_item(with_remote(no_commits=True), counts_of(3, 0)).tip == gitstate.NO_COMMITS_TIP


@pytest.mark.parametrize("busy", [gitstate.BUSY_SCAN, gitstate.BUSY_IMPORT, gitstate.BUSY_MIGRATION, gitstate.BUSY_CATALOG])
def test_push_has_no_busy_rule(busy):
    assert push_item(with_remote(), busy=busy).enabled


def test_a_count_of_another_branch_is_never_shown():
    assert push_item(with_remote(), counts_of(5, 0, branch="parts")) == push_item(with_remote())


def test_the_host_of_a_count_is_used_when_the_state_names_none():
    got = push_item(state(1, remote="x/y", remote_host=None), counts_of(1, 0, host="example.org"))
    assert got.tip == "Send your 1 new commit to example.org."


def test_a_zero_count_never_shows_in_the_text():
    assert gitstate.push_text(0) == "&Push" and gitstate.push_text(None) == "&Push"
    assert gitstate.push_text(3) == "&Push (3 commits)"


# -- Git > Pull: rules 1 to 3, the busy rules 4 to 7, 9, 10 and 11 (plan 22-16) ----------------------------------------------


def pull_item(given, counts=None, busy=None):
    return menu_states(given, busy=busy, counts=counts)[gitstate.PULL]


def test_pull_before_any_check_is_plain_and_enabled():
    tip = "Bring changes from github.com into Custom. Only clean updates are applied."
    assert pull_item(with_remote()) == gitstate.ItemState("Pu&ll", True, tip)
    assert pull_item(None).tip == tip.replace("github.com", "the remote")


@pytest.mark.parametrize(
    ("behind", "text", "tip"),
    [
        (1, "Pu&ll (1 commit)", "Bring 1 new commit from github.com into Custom. Only clean updates are applied."),
        (3, "Pu&ll (3 commits)", "Bring 3 new commits from github.com into Custom. Only clean updates are applied."),
    ],
)
def test_pull_after_a_check_with_news_names_how_many(behind, text, tip):
    assert pull_item(with_remote(), counts_of(0, behind)) == gitstate.ItemState(text, True, tip)


def test_both_sides_having_news_keeps_pull_enabled_and_push_waits():
    assert pull_item(with_remote(), counts_of(2, 1)).enabled
    assert pull_item(with_remote(), counts_of(2, 1)).text == "Pu&ll (1 commit)"


@pytest.mark.parametrize("ahead", [0, 2])
def test_pull_is_plain_and_enabled_when_a_check_found_nothing_to_bring(ahead):
    got = pull_item(with_remote(), counts_of(ahead, 0))
    assert got == gitstate.ItemState("Pu&ll", True, "The last check found nothing to pull. Press to ask github.com again and bring what is new.")


def test_pull_follows_rules_1_to_3_then_the_busy_rules_then_9_and_10_in_order():
    assert pull_item(GitState(False, None, False, None, False, None, None)).tip == gitstate.GIT_MISSING_TIP
    old = pull_item(with_remote(version=(2, 31, 1)))
    assert not old.enabled and "Git 2.32 or newer; Git 2.31.1 was found" in old.tip
    assert pull_item(with_remote(version=(2, 32))).enabled
    refused = pull_item(GitState(True, CHECKED, False, None, False, 0, 0, "github.com/o/r", "github.com"))
    assert refused.tip == gitstate.NOT_A_REPOSITORY_TIP  # rule 3 before the busy rules
    assert pull_item(with_remote(), busy=gitstate.BUSY_SCAN).tip == gitstate.BUSY_SCAN
    assert pull_item(state(1), busy=gitstate.BUSY_SCAN).tip == gitstate.BUSY_SCAN  # busy before rule 9
    assert pull_item(state(1)).tip == gitstate.NO_REMOTE_TIP  # rule 9
    assert pull_item(with_remote(no_commits=True)).tip == gitstate.NO_COMMITS_TIP  # rule 10
    assert not pull_item(state(1), counts_of(0, 3)).enabled  # rule 9 wins over a kept count
    assert pull_item(with_remote(no_commits=True), counts_of(0, 3)).tip == gitstate.NO_COMMITS_TIP


@pytest.mark.parametrize(
    "busy",
    [gitstate.BUSY_SCAN, gitstate.BUSY_IMPORT, gitstate.BUSY_MIGRATION, gitstate.BUSY_CATALOG, gitstate.BUSY_PULL,
     gitstate.BUSY_COMMIT],
)
def test_pull_waits_for_every_busy_reason_with_its_sentence(busy):
    assert pull_item(with_remote(), counts_of(0, 2), busy=busy) == gitstate.ItemState("Pu&ll", False, busy)


def test_the_two_busy_sentences_only_pull_knows():
    assert gitstate.BUSY_PULL == "Wait for the pull to finish."
    assert gitstate.BUSY_COMMIT == "Close the Commit Changes window first."


def test_a_count_of_another_branch_is_never_shown_for_pull_either():
    assert pull_item(with_remote(), counts_of(0, 5, branch="parts")) == pull_item(with_remote())


def test_a_zero_count_never_shows_in_the_pull_text():
    assert gitstate.pull_text(0) == "Pu&ll" and gitstate.pull_text(None) == "Pu&ll"
    assert gitstate.pull_text(1) == "Pu&ll (1 commit)"


# -- the count after a commit: from the answer last read, with no network call ---------------------------------------------


def with_rev_list(ctx, answers):
    inner = ctx.runner
    seen = []

    def runner(argv, **kwargs):
        if "rev-list" in argv:
            key = " ".join(argv[argv.index("rev-list"):])
            seen.append(key)
            text = answers.get(key)
            code = 0 if text is not None else 1
            return subprocess.CompletedProcess(argv, code, stdout=(text or "").encode("utf-8"), stderr=b"")
        return inner(argv, **kwargs)

    return GitContext(ctx.exe, runner), seen


def test_a_read_without_a_tip_counts_nothing_and_starts_no_rev_list(tmp_path):
    root = make_collection(tmp_path / "lib")
    ctx, seen = with_rev_list(fake_git(root)[0], {})
    assert gitstate.read_git_state(root, git=ctx).ahead_of_tip is None
    assert seen == []


def test_a_read_with_the_tip_counts_the_commits_the_remote_does_not_hold(tmp_path):
    root = make_collection(tmp_path / "lib")
    tip = "a" * 40
    ctx, seen = with_rev_list(fake_git(root)[0], {f"rev-list --count {tip}..HEAD": "3\n"})
    assert gitstate.read_git_state(root, git=ctx, tip=tip).ahead_of_tip == 3
    assert seen == [f"rev-list --count {tip}..HEAD"]


def test_a_remote_without_the_branch_counts_every_commit(tmp_path):
    root = make_collection(tmp_path / "lib")
    ctx, seen = with_rev_list(fake_git(root)[0], {"rev-list --count HEAD": "9\n"})
    assert gitstate.read_git_state(root, git=ctx, tip="").ahead_of_tip == 9


def test_a_custom_without_a_commit_counts_nothing(tmp_path):
    root = make_collection(tmp_path / "lib")
    ctx, seen = with_rev_list(fake_git(root, head="")[0], {"rev-list --count HEAD": "0\n"})
    assert gitstate.read_git_state(root, git=ctx, tip="").ahead_of_tip is None and seen == []


# -- Libraries > Delete Part...: rules 4 to 7 and the selection, never rules 1 to 3 (plan 22-18) ---------------------


def delete_item(given, busy=None, selected=True):
    return menu_states(given, busy=busy, part_selected=selected)[gitstate.DELETE_PART]


NO_GIT = GitState(False, None, False, None, False, None, None)
OLD_GIT = GitState(True, (2, 1), True, "main", False, 0, 0)
NOT_A_REPOSITORY = GitState(True, CHECKED, False, None, False, None, None)


def test_the_delete_item_is_enabled_for_one_selected_part_with_its_tip():
    expected = gitstate.ItemState(
        "Delete &Part...", True, "Delete the selected part from its library in Custom. You are asked first."
    )
    assert delete_item(state(1)) == expected
    assert delete_item(None) == expected  # before the first Git answer it is the same: it needs no Git


@pytest.mark.parametrize("given", [NO_GIT, OLD_GIT, NOT_A_REPOSITORY], ids=["no git", "old git", "not a repository"])
def test_the_delete_item_needs_no_git_and_no_repository(given):
    assert delete_item(given).enabled
    assert delete_item(given, busy=gitstate.BUSY_SCAN).tip == gitstate.BUSY_SCAN


@pytest.mark.parametrize(
    "busy",
    [
        "Wait for the scan to finish.",
        "Close the import window first.",
        "Close the migration window first.",
        "Wait for the library catalog to finish.",
        "Wait for the pull to finish.",
        "Wait for the delete to finish.",
    ],
)
def test_the_delete_item_waits_with_the_busy_sentence_of_rules_4_to_7(busy):
    found = delete_item(state(1), busy=busy)
    assert (found.enabled, found.tip) == (False, busy)
    # the busy sentence wins over the selection: the first failing reason is shown
    assert delete_item(state(1), busy=busy, selected=False).tip == busy


def test_the_delete_item_without_one_part_selected_says_what_to_select():
    found = delete_item(state(1), selected=False)
    assert (found.enabled, found.text) == (False, "Delete &Part...")
    assert found.tip == "Select one part of Custom in the Symbols list first."
    assert delete_item(NO_GIT, selected=False).tip == found.tip


def test_the_delete_busy_sentence_is_the_one_of_the_contract_and_belongs_to_no_other_item():
    assert gitstate.BUSY_DELETE == "Wait for the delete to finish."
    states = menu_states(state(1), busy=gitstate.BUSY_DELETE, part_selected=True)
    assert states[gitstate.COMMIT_CHANGES].tip == gitstate.BUSY_DELETE and states[gitstate.PULL].tip == gitstate.BUSY_DELETE
    # reading and sending items have no busy rule
    assert states[gitstate.HISTORY].enabled and states[gitstate.GIT_IDENTITY].enabled
