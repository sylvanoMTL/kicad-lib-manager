"""Git > Pull against real local bare repositories (Phase 22-16, slow): the move forward, and everything that must stop it.

Another computer is a second working copy of the linked bare repository (gitfixtures.second_clone): its commits are what
a Pull brings. No process leaves the machine: Git reaches the remote through `url.<folder>.insteadOf`, with the test-only
permission for local addresses. Every refusal proves HEAD, the index and every file of Custom are as they were.
"""

import hashlib
from pathlib import Path

import pytest
from gitfixtures import (
    commit_file, locked_file, make_remote_for, make_superproject, requires_git, second_clone, start_merge_conflict,
    sync_git, write_hook,
)

from kicad_lib_manager import gitsync, gittexts
from kicad_lib_manager.models import Severity

pytestmark = [pytest.mark.slow, requires_git]

HOST = "example.invalid"
LIBRARY = "Symbols/Atomic_Connector.kicad_sym"


def snapshot(repos):
    """HEAD, the index bytes, the digest of every working file of Custom and Git's list of changes: what a refusal must keep."""
    custom = repos.custom
    head = repos.git(custom, "rev-parse", "HEAD").strip()
    index = Path(repos.git(custom, "rev-parse", "--git-path", "index").strip())
    index = index if index.is_absolute() else custom / index
    files = {}
    for path in sorted(custom.rglob("*")):
        relative = path.relative_to(custom)
        if path.is_file() and ".git" not in relative.parts:
            files[relative.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    status = repos.git(custom, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    return head, index.read_bytes(), files, status, repos.git(custom, "symbolic-ref", "HEAD").strip()


@pytest.fixture
def world(tmp_path):
    """A Custom linked to a bare remote that holds all its commits, and another computer's copy of that remote."""
    repos = make_superproject(tmp_path / "world")
    bare = make_remote_for(repos, shared=True)
    return repos, second_clone(repos, bare)


def run_pull(repos, **kwargs):
    return gitsync.pull(repos.parent, git=sync_git(), **kwargs)


def test_pull_moves_forward(world):
    repos, other = world
    repos.git(repos.custom, "fetch", "origin")  # the tracking branch exists, as after any earlier check
    before = repos.git(repos.custom, "rev-list", "--count", "HEAD").strip()
    old_text = (repos.custom / LIBRARY).read_bytes()
    tip = other.change(
        {LIBRARY: old_text + b"\n; changed on another computer\n", "Symbols/Atomic_New.kicad_sym": "(kicad_symbol_lib)\n",
         "3DModels/new.step": "step\n"},
        message="Add a part",
    )
    (repos.custom / "my_notes.txt").write_text("not committed\n", encoding="utf-8")  # unrelated work of this computer
    steps = []

    outcome = run_pull(repos, on_step=steps.append)

    assert outcome.kind == gitsync.PULLED and outcome.ok and outcome.level == Severity.SUCCESS
    assert outcome.text == f"Pulled 1 commit from {HOST}. 3 files changed in Custom."
    assert outcome.files == (LIBRARY, "3DModels/new.step", "Symbols/Atomic_New.kicad_sym") or set(outcome.files) == {
        LIBRARY, "3DModels/new.step", "Symbols/Atomic_New.kicad_sym"}
    assert (outcome.ahead, outcome.behind, outcome.tip) == (0, 0, tip)
    # Custom is exactly the remote's newest commit: the branch, the index and the files; nothing was committed
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == tip
    assert int(repos.git(repos.custom, "rev-list", "--count", "HEAD").strip()) == int(before) + 1
    assert repos.git(repos.custom, "symbolic-ref", "HEAD").strip() == "refs/heads/main"
    assert (repos.custom / LIBRARY).read_bytes().endswith(b"; changed on another computer\n")
    assert (repos.custom / "3DModels/new.step").is_file()
    status = repos.git(repos.custom, "status", "--porcelain=v1", "--untracked-files=all").strip()
    assert status == "?? my_notes.txt"  # the unrelated file is untouched and nothing else differs from the commit
    assert (repos.custom / "my_notes.txt").read_text(encoding="utf-8") == "not committed\n"
    assert steps[-1] == gittexts.PULL_UPDATING


def test_pull_brings_several_commits_and_a_deleted_file(world):
    repos, other = world
    other.change({"3DModels/one.step": "1\n"}, message="One")
    tip = other.change({"3DModels/two.step": "2\n"}, delete=["3DModels/one.step"], message="Two")
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.PULLED
    assert outcome.text == f"Pulled 2 commits from {HOST}. 1 file changed in Custom."  # one.step came and went: no change
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == tip
    assert not (repos.custom / "3DModels/one.step").exists() and (repos.custom / "3DModels/two.step").is_file()


def test_nothing_to_pull_says_so_and_changes_nothing(world):
    repos, _other = world
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.NOTHING_TO_PULL and outcome.ok and outcome.level == Severity.INFO
    assert outcome.text == f"Nothing to pull: Custom already has everything from {HOST}."
    assert snapshot(repos) == before


def test_commits_only_this_computer_has_are_nothing_to_pull_and_are_kept(world):
    repos, _other = world
    mine = commit_file(repos, repos.custom, "mine.txt", b"mine\n", "Mine")
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.NOTHING_TO_PULL
    assert (outcome.ahead, outcome.behind) == (1, 0)
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == mine
    assert snapshot(repos) == before


def test_an_empty_remote_has_nothing_to_pull(tmp_path):
    repos = make_superproject(tmp_path / "world")
    make_remote_for(repos)  # linked, but nothing was ever sent to it
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.NOTHING_TO_PULL
    assert snapshot(repos) == before


def test_both_sides_with_news_write_nothing_in_this_version(world):
    repos, other = world
    other.change({"3DModels/theirs.step": "t\n"})
    commit_file(repos, repos.custom, "3DModels/mine.step", b"m\n", "Mine")
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.BOTH and not outcome.ok
    assert (outcome.ahead, outcome.behind) == (1, 1)
    assert "Nothing was changed." in outcome.text
    assert snapshot(repos) == before


def test_a_repository_that_was_not_made_from_custom_is_never_joined(tmp_path):
    repos = make_superproject(tmp_path / "world")
    make_remote_for(repos, later=1)  # its history has nothing in common with Custom
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.UNRELATED
    assert outcome.text == gittexts.not_made_from_custom(HOST)
    assert snapshot(repos) == before


# -- work that is not committed is never overwritten (T-22-57) ----------------------------------------------------------


def test_an_uncommitted_edit_of_a_file_the_update_changes_stops_the_pull_and_names_it(world):
    repos, other = world
    other.change({LIBRARY: (repos.custom / LIBRARY).read_bytes() + b"\n; theirs\n"})
    (repos.custom / LIBRARY).write_bytes((repos.custom / LIBRARY).read_bytes() + b"\n; mine\n")
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.UNCOMMITTED and not outcome.ok and outcome.level == Severity.ERROR
    assert outcome.files == (LIBRARY,)
    assert outcome.text == (
        "Nothing was changed. These files have changes that are not committed, and the update would overwrite them: "
        f"{LIBRARY}. Commit them first (Git > Commit Changes...), then pull."
    )
    assert snapshot(repos) == before
    assert (repos.custom / LIBRARY).read_bytes().endswith(b"; mine\n")


def test_a_staged_change_in_the_way_stops_the_pull(world):
    repos, other = world
    other.change({LIBRARY: (repos.custom / LIBRARY).read_bytes() + b"\n; theirs\n"})
    (repos.custom / LIBRARY).write_bytes((repos.custom / LIBRARY).read_bytes() + b"\n; mine\n")
    repos.git(repos.custom, "add", "--", LIBRARY)
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.UNCOMMITTED and outcome.files == (LIBRARY,)
    assert snapshot(repos) == before


def test_a_deleted_file_that_is_not_committed_stands_in_the_way(world):
    repos, other = world
    other.change({LIBRARY: (repos.custom / LIBRARY).read_bytes() + b"\n; theirs\n"})
    (repos.custom / LIBRARY).unlink()
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.UNCOMMITTED and outcome.files == (LIBRARY,)
    assert snapshot(repos) == before


def test_an_untracked_file_where_the_update_adds_one_stops_the_pull(world):
    repos, other = world
    other.change({"3DModels/new.step": "theirs\n"})
    (repos.custom / "3DModels/new.step").write_text("mine\n", encoding="utf-8")
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.UNCOMMITTED and outcome.files == ("3DModels/new.step",)
    assert snapshot(repos) == before
    assert (repos.custom / "3DModels/new.step").read_text(encoding="utf-8") == "mine\n"


def test_a_file_that_differs_only_by_letter_case_stands_in_the_way(world):
    repos, other = world
    other.change({"3DModels/Part.step": "theirs\n"})
    (repos.custom / "3DModels/part.step").write_text("mine\n", encoding="utf-8")
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.UNCOMMITTED
    assert [name.casefold() for name in outcome.files] == ["3dmodels/part.step"]
    assert snapshot(repos) == before


def test_a_file_where_the_update_wants_a_folder_stands_in_the_way(world):
    repos, other = world
    other.change({"3DModels/sub/new.step": "theirs\n"})
    (repos.custom / "3DModels/sub").write_text("mine, a file\n", encoding="utf-8")
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.UNCOMMITTED and outcome.files == ("3DModels/sub",)
    assert snapshot(repos) == before


def test_a_file_the_ignore_rules_hide_is_not_overwritten_either(world):
    repos, other = world
    other.write("3DModels/old.bak", "theirs\n")  # the collection ignores *.bak, but another computer committed one anyway
    repos.git(other.folder, "add", "-f", "--", "3DModels/old.bak")
    other.commit("Add a backup file")
    other.push()
    (repos.custom / "3DModels/old.bak").write_text("mine\n", encoding="utf-8")
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.UNCOMMITTED and outcome.files == ("3DModels/old.bak",)
    assert snapshot(repos) == before
    assert (repos.custom / "3DModels/old.bak").read_text(encoding="utf-8") == "mine\n"


def test_other_uncommitted_work_stays_and_the_users_auto_stash_setting_is_not_used(world):
    repos, other = world
    repos.git(repos.custom, "config", "merge.autoStash", "true")
    repos.git(repos.custom, "config", "rebase.autoStash", "true")
    other.change({"3DModels/theirs.step": "t\n"})
    (repos.custom / LIBRARY).write_bytes((repos.custom / LIBRARY).read_bytes() + b"\n; mine\n")
    repos.git(repos.custom, "add", "--", LIBRARY)  # staged and unrelated to the update
    (repos.custom / "notes.txt").write_text("untracked\n", encoding="utf-8")
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.PULLED
    assert repos.git(repos.custom, "stash", "list").strip() == ""  # nothing was set aside
    status = repos.git(repos.custom, "status", "--porcelain=v1", "--untracked-files=all").splitlines()
    assert status == [f"M  {LIBRARY}", "?? notes.txt"]


# -- a file another program holds open: refused before anything is written -----------------------------------------------


def test_a_file_held_open_by_another_program_stops_the_pull_before_anything_is_written(world):
    repos, other = world
    other.change({LIBRARY: (repos.custom / LIBRARY).read_bytes() + b"\n; theirs\n", "3DModels/new.step": "new\n"})
    before = snapshot(repos)
    with locked_file(repos.custom / LIBRARY):
        outcome = run_pull(repos)
    assert outcome.kind == gitsync.FILES_IN_USE and not outcome.ok and outcome.level == Severity.ERROR
    assert outcome.files == (LIBRARY,)
    assert outcome.text == (
        f"Nothing was changed. {LIBRARY} is in use by another program, so the update cannot replace it. "
        "Close the program that has it open (KiCad, for example), then pull again."
    )
    assert snapshot(repos) == before
    assert not (repos.custom / "3DModels/new.step").exists()  # not even the files that could have been written


# -- the steps before and around the update ------------------------------------------------------------------------------


def test_an_unfinished_git_step_in_custom_is_refused_before_the_network_is_asked(world, _no_network_git):
    repos, other = world
    other.change({"3DModels/theirs.step": "t\n"})
    start_merge_conflict(repos, repos.custom, LIBRARY)
    before = snapshot(repos)
    started = len(_no_network_git.started)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.UNFINISHED
    assert outcome.text == gittexts.UNFINISHED_STEP
    assert len(_no_network_git.started) == started  # no process was started
    assert snapshot(repos) == before


def test_cancel_works_until_the_update_and_nothing_changes(world, _no_network_git):
    repos, other = world
    other.change({"3DModels/theirs.step": "t\n"})
    before = snapshot(repos)
    applied = []

    def stop_after_the_fetch():
        return len(_no_network_git.started) >= 2  # the listing and the fetch have run

    outcome = run_pull(repos, stop=stop_after_the_fetch, on_apply=lambda: applied.append(1))
    assert outcome.kind == gitsync.CANCELLED and outcome.text == "Cancelled. Nothing was changed."
    assert applied == []  # the files were never reached
    assert snapshot(repos) == before


def test_on_apply_is_told_once_right_before_the_files_are_written(world):
    repos, other = world
    other.change({"3DModels/theirs.step": "t\n"})
    seen = []

    def on_apply():
        seen.append((repos.git(repos.custom, "rev-parse", "HEAD").strip(), (repos.custom / "3DModels/theirs.step").exists()))

    outcome = run_pull(repos, on_apply=on_apply)
    assert outcome.kind == gitsync.PULLED
    assert len(seen) == 1 and seen[0][1] is False  # told while Custom was still as before


def test_a_script_of_the_user_that_fails_after_the_update_does_not_change_the_success(world):
    repos, other = world
    other.change({"3DModels/theirs.step": "t\n"})
    write_hook(repos, repos.custom, "post-merge", "#!/bin/sh\necho 'the script of the user failed' >&2\nexit 1\n")
    tip = other.tip()
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.PULLED
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == tip
    assert (repos.custom / "3DModels/theirs.step").is_file()


def test_the_update_never_starts_a_command_outside_the_apply_list(world, monkeypatch):
    repos, other = world
    other.change({"3DModels/theirs.step": "t\n"})
    seen = []
    real = gitsync._apply_argv

    def watching(git, sub, args, repo):
        seen.append((sub, list(args)))
        return real(git, sub, args, repo)

    monkeypatch.setattr(gitsync, "_apply_argv", watching)
    tip = other.tip()
    run_pull(repos)
    assert seen == [("merge", ["--ff-only", tip])]
