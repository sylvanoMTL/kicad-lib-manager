"""Check Remote against real local bare repositories (Phase 22-14, slow): the answers, what it must not touch, and the policy.

No process leaves the machine: the remote is a bare repository in the test folder that Git reaches through
`url.<folder>.insteadOf`, with the test-only permission for local addresses. The account-wide and system settings are not
read: the per-test user folders (tests/conftest.py) hold no Git settings, and every repository has its own identity.
"""

import hashlib
import subprocess
from pathlib import Path

import pytest
from gitfixtures import GIT, commit_file, make_remote_for, make_superproject, requires_git, sync_git

from kicad_lib_manager import gitsync, gittexts
from kicad_lib_manager.counts import plural

pytestmark = [pytest.mark.slow, requires_git]

HOST = "example.invalid"


def snapshot(repos):
    """HEAD, the index bytes and the digest of every working file of Custom: what a check must leave as it was."""
    custom = repos.custom
    head = repos.git(custom, "rev-parse", "HEAD").strip()
    index = Path(repos.git(custom, "rev-parse", "--git-path", "index").strip())
    index = index if index.is_absolute() else custom / index
    files = {}
    for path in sorted(custom.rglob("*")):
        relative = path.relative_to(custom)
        if path.is_file() and path.name != ".git" and ".git" not in relative.parts:
            files[relative.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return head, index.read_bytes(), files, repos.git(custom, "symbolic-ref", "HEAD").strip()


@pytest.fixture
def repos(tmp_path):
    return make_superproject(tmp_path / "world")


def run_check(repos, **kwargs):
    return gitsync.check_remote(repos.parent, git=sync_git(), **kwargs)


def test_two_commits_ahead_and_one_behind_are_counted_and_nothing_of_custom_changes(repos):
    make_remote_for(repos, shared=True, later=1)
    commit_file(repos, repos.custom, "mine_1.txt", b"1\n", "Mine 1")
    commit_file(repos, repos.custom, "mine_2.txt", b"2\n", "Mine 2")
    before = snapshot(repos)

    outcome = run_check(repos)

    assert outcome.kind == gitsync.NEWS and outcome.ok
    assert outcome.text == f"{HOST}: you have 2 commits to push and 1 commit to pull."
    assert (outcome.ahead, outcome.behind, outcome.host, outcome.branch) == (2, 1, HOST, "main")
    assert len(outcome.tip) == 40
    assert snapshot(repos) == before  # the working files, the index and HEAD are byte for byte as they were


def test_a_second_check_gives_the_same_answer_and_does_not_fetch_again(repos, _no_network_git):
    make_remote_for(repos, shared=True, later=1)
    commit_file(repos, repos.custom, "mine_1.txt", b"1\n", "Mine 1")

    first = run_check(repos)
    started_after_first = len(_no_network_git.started)
    second = run_check(repos)

    assert second == first
    # the first check listed the heads and fetched the one branch (the remote's commit was not known); the second only listed
    assert started_after_first == 2
    assert len(_no_network_git.started) == 3
    tip = repos.git(repos.custom, "rev-parse", "refs/remotes/origin/main").strip()
    assert tip == first.tip


def test_an_up_to_date_custom_says_so(repos):
    make_remote_for(repos, shared=True)
    outcome = run_check(repos)
    assert outcome.kind == gitsync.UP_TO_DATE
    assert outcome.text == f"{HOST}: Custom is up to date."


def test_an_empty_remote_says_how_many_commits_wait_to_be_pushed(repos):
    make_remote_for(repos)
    total = int(repos.git(repos.custom, "rev-list", "--count", "HEAD").strip())
    before = snapshot(repos)
    outcome = run_check(repos)
    assert outcome.kind == gitsync.EMPTY and outcome.ok
    assert outcome.text == f"{HOST} is empty: you have {plural(total, 'commit')} to push."
    assert (outcome.ahead, outcome.behind, outcome.tip) == (total, 0, "")
    assert snapshot(repos) == before


def test_a_remote_without_this_branch_says_so(repos):
    make_remote_for(repos, shared=True, branch="other")
    outcome = run_check(repos)
    assert outcome.kind == gitsync.NO_BRANCH
    assert outcome.text.startswith(f"{HOST} has no branch main yet: you have ")
    assert outcome.behind == 0 and outcome.ahead >= 1


def test_a_remote_made_from_something_else_is_refused_and_nothing_is_joined_or_written(repos):
    make_remote_for(repos, later=1)  # not shared: its history has nothing in common with Custom
    before = snapshot(repos)

    outcome = run_check(repos)

    assert outcome.kind == gitsync.UNRELATED and not outcome.ok
    assert outcome.text == gittexts.not_made_from_custom(HOST)
    assert snapshot(repos) == before  # nothing was joined: no merge, no new commit, no file written
    assert repos.git(repos.custom, "log", "--oneline", "-3").count("Remote commit") == 0


def test_cancel_ends_the_process_and_changes_nothing(repos):
    make_remote_for(repos, shared=True, later=1)
    before = snapshot(repos)

    outcome = run_check(repos, stop=lambda: True)

    assert outcome.kind == gitsync.CANCELLED
    assert outcome.text == "Cancelled. Nothing was changed."
    assert snapshot(repos) == before


def test_the_policy_blocks_every_transport_but_https_even_when_a_remote_names_one(repos, tmp_path):
    """The real argv of the policy, without the test permission: the file, ssh and ext transports are refused by Git itself."""
    custom = repos.custom
    bare = make_remote_for(repos, shared=True)
    plain = gitsync.SyncGit(Path(GIT))  # no test permission
    env = gitsync._env()

    def ls_remote(address):
        argv = gitsync._argv(plain, "ls-remote", ["--heads", "--", address], custom)
        return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)

    for address in (bare.as_posix(), "ssh://example.invalid/o/r.git", "ext::git --version"):
        done = ls_remote(address)
        assert done.returncode != 0, address
        assert "not allowed" in done.stderr, (address, done.stderr)
        assert gitsync.classify(gitsync.SyncRun(done.returncode, done.stdout, tuple(done.stderr.splitlines()))) == (
            gittexts.UNSUPPORTED
        )
