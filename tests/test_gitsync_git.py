"""Check Remote against real local bare repositories (Phase 22-14, slow): the answers, what it must not touch, and the policy.

No process leaves the machine: the remote is a bare repository in the test folder that Git reaches through
`url.<folder>.insteadOf`, with the test-only permission for local addresses. The account-wide and system settings are not
read: the per-test user folders (tests/conftest.py) hold no Git settings, and every repository has its own identity.
"""

import hashlib
import subprocess
from pathlib import Path

import pytest
from gitfixtures import GIT, commit_file, make_remote_for, make_superproject, requires_git, sync_git, write_hook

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


# -- Push (plan 22-15): to a local bare repository standing in for the user's repository ---------------------------------


def run_push(repos, **kwargs):
    return gitsync.push(repos.parent, git=sync_git(), **kwargs)


def remote_heads(repos, bare):
    """Every ref of the bare repository as {ref: sha}: what the remote holds."""
    found = {}
    for line in repos.git(bare, "for-each-ref", "--format=%(refname) %(objectname)").splitlines():
        ref, _, sha = line.partition(" ")
        found[ref] = sha
    return found


def head_of(repos):
    return repos.git(repos.custom, "rev-parse", "HEAD").strip()


def test_push_creates_the_branch_on_an_empty_remote_and_links_it(repos):
    bare = make_remote_for(repos)
    total = int(repos.git(repos.custom, "rev-list", "--count", "HEAD", "--not", "--remotes=origin").strip())
    before = snapshot(repos)

    outcome = run_push(repos)

    assert outcome.kind == gitsync.PUSHED and outcome.ok
    assert outcome.text == f"Pushed {plural(total, 'commit')} to {HOST} (branch main)."
    assert remote_heads(repos, bare) == {"refs/heads/main": head_of(repos)}  # the branch exists there with the same newest commit
    assert repos.git(repos.custom, "config", "--get", "branch.main.remote").strip() == "origin"
    assert repos.git(repos.custom, "config", "--get", "branch.main.merge").strip() == "refs/heads/main"
    assert repos.git(repos.custom, "rev-parse", "origin/main").strip() == head_of(repos)  # later counts are known
    assert (outcome.ahead, outcome.behind, outcome.tip) == (0, 0, head_of(repos))
    assert snapshot(repos) == before  # the working files, the index and HEAD are as they were


def test_push_sends_only_the_new_commits(repos):
    bare = make_remote_for(repos, shared=True)
    old_tip = remote_heads(repos, bare)["refs/heads/main"]
    commit_file(repos, repos.custom, "mine_1.txt", b"1\n", "Mine 1")
    commit_file(repos, repos.custom, "mine_2.txt", b"2\n", "Mine 2")

    outcome = run_push(repos)

    assert outcome.text == f"Pushed 2 commits to {HOST} (branch main)."
    assert remote_heads(repos, bare) == {"refs/heads/main": head_of(repos)}
    assert repos.git(bare, "rev-list", "--count", f"{old_tip}..main").strip() == "2"


def test_push_twice_says_nothing_to_push_and_changes_nothing(repos):
    bare = make_remote_for(repos)
    first = run_push(repos)
    assert first.kind == gitsync.PUSHED
    after_first = remote_heads(repos, bare)
    before = snapshot(repos)

    second = run_push(repos)

    assert second.kind == gitsync.NOTHING_TO_PUSH and second.ok
    assert second.text == f"Nothing to push: {HOST} already has all your commits."
    assert remote_heads(repos, bare) == after_first and snapshot(repos) == before


def test_push_sends_the_one_branch_and_no_tag_no_other_branch_even_with_settings_that_would_widen_it(repos):
    bare = make_remote_for(repos)
    custom = repos.custom
    repos.git(custom, "tag", "-a", "-m", "a tag", "v1")
    repos.git(custom, "branch", "side")
    repos.git(custom, "config", "push.followTags", "true")  # the user's own settings that would send tags along ...
    repos.git(custom, "config", "remote.origin.mirror", "true")  # ... or every branch, deleting what the remote has
    repos.git(custom, "config", "remote.origin.push", "+refs/heads/*:refs/heads/*")

    outcome = run_push(repos)

    assert outcome.kind == gitsync.PUSHED, outcome.text
    assert remote_heads(repos, bare) == {"refs/heads/main": head_of(repos)}  # no tag, no side branch


def test_a_remote_that_moved_on_refuses_and_its_branch_is_unchanged_and_the_counts_show_both_sides(repos):
    bare = make_remote_for(repos, shared=True, later=1)
    theirs = remote_heads(repos, bare)["refs/heads/main"]
    commit_file(repos, repos.custom, "mine_1.txt", b"1\n", "Mine 1")
    before = snapshot(repos)

    outcome = run_push(repos)

    assert outcome.kind == gittexts.REJECTED_NEWS and not outcome.ok
    assert outcome.text == (
        f"{HOST} did not accept the push because it holds commits you do not have. Nothing was sent. "
        "Use Git > Pull first, then push again."
    )
    assert remote_heads(repos, bare) == {"refs/heads/main": theirs}  # nothing of the remote was overwritten
    assert (outcome.ahead, outcome.behind, outcome.tip) == (1, 1, theirs)  # what the remote has is learned for the menu
    assert snapshot(repos)[0] == before[0] and snapshot(repos)[2] == before[2]  # HEAD and the working files are untouched


def test_a_remote_that_gains_a_commit_between_the_count_and_the_push_is_not_overwritten(repos):
    bare = make_remote_for(repos, shared=True)
    commit_file(repos, repos.custom, "mine_1.txt", b"1\n", "Mine 1")
    counted = run_check(repos)  # the menu now says: you have 1 commit to push
    assert (counted.ahead, counted.behind) == (1, 0)
    # another computer pushes in between
    clone = repos.root / "other_computer"
    repos.git(repos.root, "clone", str(bare), str(clone))
    theirs = commit_file(repos, clone, "theirs.txt", b"t\n", "Theirs")
    repos.git(clone, "push", "origin", "HEAD:main")

    outcome = run_push(repos)

    assert outcome.kind == gittexts.REJECTED_NEWS
    assert remote_heads(repos, bare) == {"refs/heads/main": theirs}
    assert (outcome.ahead, outcome.behind) == (1, 1)


def test_a_repository_that_was_not_made_from_custom_gets_the_other_sentence_and_receives_nothing(repos):
    bare = make_remote_for(repos, later=1)  # not shared: its history has nothing in common with Custom
    theirs = remote_heads(repos, bare)
    before = snapshot(repos)

    outcome = run_push(repos)

    assert outcome.kind == gitsync.UNRELATED and not outcome.ok
    assert outcome.text == gittexts.not_made_from_custom(HOST)
    assert remote_heads(repos, bare) == theirs and snapshot(repos) == before


def test_a_hook_of_the_remote_that_refuses_gives_the_other_sentence_with_the_hosts_lines(repos):
    bare = make_remote_for(repos)
    write_hook(repos, bare, "pre-receive", "#!/bin/sh\necho 'this repository is read only today' >&2\nexit 1\n")

    outcome = run_push(repos)

    assert outcome.kind == gittexts.REJECTED_OTHER and not outcome.ok and not outcome.uncertain
    assert outcome.text == f"{HOST} refused the push. Nothing was sent. Press Show for the reason it gave."
    assert any("this repository is read only today" in line for line in outcome.output)
    assert remote_heads(repos, bare) == {}  # the remote's branch was not created


def test_a_stop_before_the_push_sends_nothing(repos):
    bare = make_remote_for(repos)
    outcome = run_push(repos, stop=lambda: True)
    assert outcome.kind == gitsync.CANCELLED and outcome.text == "Cancelled. Nothing was sent."
    assert remote_heads(repos, bare) == {}


@pytest.mark.parametrize(
    ("message", "key"),
    [
        ("error: GH007: Your push would publish a private email address.", gittexts.PRIVATE_EMAIL),
        ("error: GH006: Protected branch update failed for refs/heads/main.", gittexts.PROTECTED_BRANCH),
        ("error: File big.bin is 120.00 MB; this exceeds GitHub's file size limit of 100.00 MB", gittexts.TOO_LARGE),
    ],
)
def test_the_three_refusals_of_a_host_are_told_apart_and_nothing_reaches_the_remote(repos, message, key):
    bare = make_remote_for(repos)
    write_hook(repos, bare, "pre-receive", f'#!/bin/sh\necho "{message}" >&2\nexit 1\n')

    outcome = run_push(repos)

    assert outcome.kind == key and not outcome.ok and not outcome.uncertain
    assert outcome.text == gittexts.network_failure(key, "push", HOST, "main")
    assert remote_heads(repos, bare) == {}


def test_cancel_after_the_commits_began_to_go_does_not_claim_what_it_cannot_know_and_check_remote_tells(repos):
    bare = make_remote_for(repos)
    marker = repos.root / "hook_started"
    # the remote is busy in its hook after it has received everything: the push is cancelled right then
    write_hook(repos, bare, "pre-receive", "#!/bin/sh\ntouch ../hook_started\nsleep 60\n")

    outcome = run_push(repos, stop=marker.exists)

    assert outcome.kind == gitsync.CANCELLED and outcome.uncertain and outcome.level.value == "warning"
    assert outcome.text == gittexts.push_cancelled_unknown(HOST)
    assert "Nothing was sent" not in outcome.text
    # how to find out: Check Remote answers from the remote itself (the hook was ended with the process tree)
    write_hook(repos, bare, "pre-receive", "#!/bin/sh\nexit 0\n")
    asked = run_check(repos)
    assert asked.kind == gitsync.EMPTY and remote_heads(repos, bare) == {}


def test_a_push_never_changes_the_remote_of_a_check_that_follows_and_the_two_agree(repos):
    bare = make_remote_for(repos)
    commit_file(repos, repos.custom, "mine_1.txt", b"1\n", "Mine 1")
    first = run_push(repos)
    asked = run_check(repos)
    assert first.kind == gitsync.PUSHED
    assert asked.kind == gitsync.UP_TO_DATE and (asked.ahead, asked.behind) == (0, 0) and asked.tip == first.tip
    assert remote_heads(repos, bare) == {"refs/heads/main": first.tip}
