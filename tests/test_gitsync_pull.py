"""Git > Pull against real local bare repositories (Phase 22-16, slow): the move forward, and everything that must stop it.

Another computer is a second working copy of the linked bare repository (gitfixtures.second_clone): its commits are what
a Pull brings. No process leaves the machine: Git reaches the remote through `url.<folder>.insteadOf`, with the test-only
permission for local addresses. Every refusal proves HEAD, the index and every file of Custom are as they were.
"""

import contextlib
import dataclasses
import hashlib
import subprocess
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
        elif path.is_dir() and ".git" not in relative.parts:
            files[relative.as_posix() + "/"] = "folder"
    status = repos.git(custom, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    return head, index.read_bytes(), files, status, repos.git(custom, "symbolic-ref", "HEAD").strip()


def state_of(repos):
    """What an undo must give back: the branch and its commit, Git's list of files (not its stat cache), every file and
    folder, the changes and the other branches. The index file itself is not compared: restored files get a new time."""
    custom = repos.custom
    head, _index, files, status, branch = snapshot(repos)
    listed = repos.git(custom, "ls-files", "-s", "-z")
    refs = repos.git(custom, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads", "refs/tags")  # not the fetched ones
    return head, files, status, branch, listed, refs, repos.git(custom, "stash", "list")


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
    assert seen == [("merge", ["--ff-only", "--no-overwrite-ignore", tip])]


# -- both sides changed something: one combining commit, or nothing at all (D-07, plan 22-17) --------------------------------

OTHER_LIBRARY = "Symbols/Atomic_Connector_Audio.kicad_sym"
FOOTPRINTS = "Footprints/Atomic_Footprints.pretty"


def mine_and_theirs(repos, other, *, mine=None, theirs=None, mine_delete=(), theirs_delete=()):
    """Another computer's commit is on the remote and this computer's own commit is in Custom (neither is on the other)."""
    their_tip = other.change(theirs or {"3DModels/theirs.step": "t\n"}, delete=theirs_delete, message="Theirs")
    for rel, data in (mine or {"3DModels/mine.step": b"m\n"}).items():
        (repos.custom / rel).parent.mkdir(parents=True, exist_ok=True)
        (repos.custom / rel).write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        repos.git(repos.custom, "add", "--", rel)
    for rel in mine_delete:
        repos.git(repos.custom, "rm", "-q", "--", rel)
    repos.git(repos.custom, "commit", "-m", "Mine")
    return repos.git(repos.custom, "rev-parse", "HEAD").strip(), their_tip


def parents_of(repos, rev="HEAD"):
    return repos.git(repos.custom, "rev-list", "--parents", "-n", "1", rev).split()[1:]


def test_different_files_changed_on_both_sides_are_combined_in_one_new_commit(world):
    repos, other = world
    old_text = (repos.custom / LIBRARY).read_bytes()
    mine, theirs = mine_and_theirs(
        repos, other, theirs={LIBRARY: old_text + b"\n; theirs\n", "3DModels/theirs.step": "t\n"},
        mine={OTHER_LIBRARY: (repos.custom / OTHER_LIBRARY).read_bytes() + b"\n; mine\n"},
    )
    steps = []
    outcome = run_pull(repos, on_step=steps.append)
    assert outcome.kind == gitsync.PULLED and outcome.ok and outcome.level == Severity.SUCCESS
    assert outcome.text == (
        f"Pulled 1 commit from {HOST} and combined them with your 1 commit (one new commit). "
        "2 files changed in Custom. Use Git > Push to send yours."
    )
    assert set(outcome.files) == {LIBRARY, "3DModels/theirs.step"}
    assert (outcome.ahead, outcome.behind, outcome.tip) == (2, 0, theirs)
    head = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    assert parents_of(repos) == [mine, theirs]  # the local commit is untouched and comes first
    assert repos.git(repos.custom, "log", "-1", "--format=%s").strip() == f"Combine changes from {HOST}"
    assert repos.git(repos.custom, "rev-list", "--count", f"{mine}..{head}").strip() == "2"  # theirs and the combining commit
    assert (repos.custom / LIBRARY).read_bytes().endswith(b"; theirs\n")  # theirs is there
    assert (repos.custom / OTHER_LIBRARY).read_bytes().endswith(b"; mine\n")  # and so is ours
    assert (repos.custom / "3DModels/theirs.step").is_file()
    assert repos.git(repos.custom, "status", "--porcelain=v1", "--untracked-files=all").strip() == ""
    assert repos.git(repos.custom, "ls-files", "-u").strip() == ""
    assert repos.git(repos.custom, "symbolic-ref", "HEAD").strip() == "refs/heads/main"
    assert steps[-1] == gittexts.PULL_UPDATING


def test_the_same_library_changed_on_both_sides_changes_nothing_and_names_it(world):
    repos, other = world
    old_text = (repos.custom / LIBRARY).read_bytes()
    mine_and_theirs(repos, other, theirs={LIBRARY: old_text + b"\n; theirs\n"}, mine={LIBRARY: old_text + b"\n; mine\n"})
    before = snapshot(repos)
    told = []
    outcome = run_pull(repos, on_apply=lambda: told.append(1))
    assert outcome.kind == gitsync.SAME_FILE and not outcome.ok and outcome.level == Severity.ERROR
    assert outcome.files == (LIBRARY,)
    assert outcome.text == (
        f"Nothing was changed. You and {HOST} both changed {LIBRARY}. The app never mixes two versions of a KiCad library "
        "file. Combine them with a Git tool outside this app (for example GitHub Desktop), then press Git > Check Remote."
    )
    assert (outcome.ahead, outcome.behind) == (1, 1)
    assert told == []
    assert snapshot(repos) == before
    assert b"<<<<<<<" not in (repos.custom / LIBRARY).read_bytes() and b"; mine\n" in (repos.custom / LIBRARY).read_bytes()


def test_a_deletion_against_a_change_of_the_same_file_refuses(world):
    repos, other = world
    other.change({"3DModels/shared.step": "1\n"}, message="Shared")
    assert run_pull(repos).kind == gitsync.PULLED
    mine_and_theirs(repos, other, theirs={}, theirs_delete=["3DModels/shared.step"], mine={"3DModels/shared.step": b"2\n"})
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.SAME_FILE and outcome.files == ("3DModels/shared.step",)
    assert snapshot(repos) == before


def test_two_footprints_that_differ_only_by_letter_case_refuse(world):
    repos, other = world
    mine_and_theirs(
        repos, other, theirs={f"{FOOTPRINTS}/Foo.kicad_mod": "theirs\n"}, mine={f"{FOOTPRINTS}/foo.kicad_mod": b"mine\n"}
    )
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.SAME_FILE
    assert [name.casefold() for name in outcome.files] == [f"{FOOTPRINTS}/foo.kicad_mod".casefold()]
    assert snapshot(repos) == before


def test_a_file_against_a_folder_of_that_name_refuses(world):
    repos, other = world
    mine_and_theirs(repos, other, theirs={"3DModels/set": "a file\n"}, mine={"3DModels/set/one.step": b"1\n"})
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.SAME_FILE and outcome.files == ("3DModels/set",)
    assert snapshot(repos) == before


def test_a_folder_renamed_on_one_side_with_a_new_file_added_in_it_on_the_other_combines_without_a_conflict(world):
    repos, other = world
    other.change({"3DModels/set/a.step": "a\n", "3DModels/set/b.step": "b\n"}, message="A set of models")
    assert run_pull(repos).kind == gitsync.PULLED
    repos.git(other.folder, "mv", "3DModels/set", "3DModels/set2")
    theirs = other.commit("Rename the folder")
    other.push()
    mine = commit_file(repos, repos.custom, "3DModels/set/c.step", b"c\n", "Add to the old folder")
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.PULLED
    assert parents_of(repos) == [mine, theirs]
    assert repos.git(repos.custom, "ls-files", "-u").strip() == ""
    assert (repos.custom / "3DModels/set2/a.step").is_file() and (repos.custom / "3DModels/set/c.step").is_file()
    assert not (repos.custom / "3DModels/set/a.step").exists()


def test_an_unrelated_uncommitted_edit_and_an_untracked_file_stay_through_a_combine(world):
    repos, other = world
    mine_and_theirs(repos, other)
    other_text = (repos.custom / "Symbols/Atomic_Capacitor.kicad_sym").read_bytes() if (
        repos.custom / "Symbols/Atomic_Capacitor.kicad_sym").exists() else None
    target = "Symbols/Atomic_Connector_Audio.kicad_sym" if other_text is None else "Symbols/Atomic_Capacitor.kicad_sym"
    (repos.custom / target).write_bytes((repos.custom / target).read_bytes() + b"\n; my unsaved edit\n")
    (repos.custom / "notes.txt").write_text("untracked\n", encoding="utf-8")
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.PULLED
    assert (repos.custom / target).read_bytes().endswith(b"; my unsaved edit\n")
    assert repos.git(repos.custom, "status", "--porcelain=v1", "--untracked-files=all").splitlines() == [f" M {target}", "?? notes.txt"]


@pytest.mark.parametrize("way", ["edit", "staged", "untracked", "other_case"])
def test_uncommitted_files_in_the_way_of_a_combine_refuse_with_their_names(world, way):
    repos, other = world
    old_text = (repos.custom / LIBRARY).read_bytes()
    theirs = {LIBRARY: old_text + b"\n; theirs\n"} if way in ("edit", "staged") else {"3DModels/Part.step": "theirs\n"}
    mine_and_theirs(repos, other, theirs=theirs)
    if way in ("edit", "staged"):
        (repos.custom / LIBRARY).write_bytes(old_text + b"\n; unsaved\n")
        if way == "staged":
            repos.git(repos.custom, "add", "--", LIBRARY)
    else:
        (repos.custom / ("3DModels/Part.step" if way == "untracked" else "3DModels/part.step")).write_text("mine\n", encoding="utf-8")
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.UNCOMMITTED and not outcome.ok
    assert len(outcome.files) == 1 and outcome.files[0].casefold() in (LIBRARY.casefold(), "3dmodels/part.step")
    assert outcome.files[0] in outcome.text
    assert snapshot(repos) == before


def test_a_file_marked_for_a_commit_that_is_unrelated_stops_a_combine_with_its_name(world):
    repos, other = world
    mine_and_theirs(repos, other)
    target = OTHER_LIBRARY
    (repos.custom / target).write_bytes((repos.custom / target).read_bytes() + b"\n; marked\n")
    repos.git(repos.custom, "add", "--", target)
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.UNCOMMITTED and outcome.files == (target,)
    assert outcome.text == (
        "Nothing was changed. These files are waiting for a commit, and the app cannot combine your commits with the new "
        f"ones while they are: {target}. Commit them first (Git > Commit Changes...), then pull."
    )
    assert snapshot(repos) == before


def drop_identity(repos):
    for key in ("user.name", "user.email"):
        repos.git(repos.custom, "config", "--local", "--unset", key)
    repos.git(repos.custom, "config", "--local", "user.useConfigOnly", "true")


def test_a_combine_without_a_git_name_and_email_is_refused_before_any_write_and_a_plain_move_needs_none(world):
    repos, other = world
    mine_and_theirs(repos, other)
    drop_identity(repos)
    before = snapshot(repos)
    told = []
    outcome = run_pull(repos, on_apply=lambda: told.append(1))
    assert outcome.kind == gitsync.NO_IDENTITY and not outcome.ok
    assert outcome.text == "Nothing was changed. " + gittexts.IDENTITY_UNKNOWN
    assert "Git > Git Name and Email..." in outcome.text
    assert told == [] and snapshot(repos) == before


def test_a_plain_move_forward_needs_no_git_name_and_email(world):
    repos, other = world
    tip = other.change({"3DModels/theirs.step": "t\n"})
    drop_identity(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.PULLED
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == tip


def test_no_conflict_mark_ever_reaches_a_library_file(world):
    repos, other = world
    old_text = (repos.custom / LIBRARY).read_bytes()
    mine_and_theirs(repos, other, theirs={LIBRARY: old_text.replace(b"(", b"(\n", 1)}, mine={LIBRARY: old_text + b"\n"})
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.SAME_FILE
    data = (repos.custom / LIBRARY).read_bytes()
    assert b"<<<<<<<" not in data and b">>>>>>>" not in data


# -- a failure at any step that writes: every file, the branch and the index are as before (T-22-39, T-22-40) ----------------


class Injected:
    """The runner of every local Git call of a Pull: all calls go to the real Git, a handler may act around one of them.

    handler(tail, run) is called for every call with its arguments after `-C <folder>` (the subcommand first) and a function
    that runs the real call; it returns the answer the app sees. `calls` holds the arguments after `-C <folder>` of every call, in order.
    """

    def __init__(self, handler=None):
        self.handler = handler
        self.calls = []

    def __call__(self, argv, **kwargs):
        tail = list(argv[argv.index("-C") + 2:])
        self.calls.append(tail)
        run = lambda: subprocess.run(argv, **kwargs)  # noqa: E731
        return self.handler(tail, run) if self.handler is not None else run()

    def subs(self):
        return [call[0] for call in self.calls]


def injected_git(handler=None):
    from kicad_lib_manager.gitsync import SyncGit

    runner = Injected(handler)
    return SyncGit(Path(gitfixtures_git()), allow_file=True, runner=runner), runner


def gitfixtures_git():
    import gitfixtures

    return gitfixtures.GIT


def pull_with(repos, handler=None, **kwargs):
    git, runner = injected_git(handler)
    return gitsync.pull(repos.parent, git=git, **kwargs), runner


def failed(run, code=1, text=b"error: injected\n"):
    """What a run that ended badly looks like to the app (the real call has already run)."""
    return subprocess.CompletedProcess(run.args, code, run.stdout, run.stderr + text)


def after_merge(action, *, code=1):
    """A handler: the real update runs and finishes, then `action()` changes something and the app is told Git ended badly."""

    def handler(tail, run):
        done = run()
        if tail[:2] == ["merge", "--ff-only"]:  # the one write into Custom (a combining commit is made outside it before)
            action()
            return failed(done, code)
        return done

    return handler


def unrelated_work(repos):
    """The user's own work that a Pull must never touch: a changed file, a staged file and an untracked file and folder."""
    (repos.custom / "Symbols/Atomic_Connector_Audio.kicad_sym").write_bytes(
        (repos.custom / "Symbols/Atomic_Connector_Audio.kicad_sym").read_bytes() + b"\n; my edit\n"
    )
    (repos.custom / "my_notes.txt").write_text("untracked\n", encoding="utf-8")
    (repos.custom / "my_folder").mkdir()
    (repos.custom / "my_folder" / "draft.step").write_text("draft\n", encoding="utf-8")


def an_update_with_every_kind_of_change(repos, other):
    """What the remote changed: a changed file, an added file in a new folder, an added file, a deleted file."""
    other.change({"3DModels/old.step": "old\n"}, message="A model")
    assert run_pull(repos).kind == gitsync.PULLED
    return other.change(
        {LIBRARY: (repos.custom / LIBRARY).read_bytes() + b"\n; theirs\n", "3DModels/new_folder/new.step": "new\n",
         "3DModels/added.step": "added\n"},
        delete=["3DModels/old.step"], message="Everything",
    )


def test_a_file_locked_after_the_check_puts_everything_back_and_names_the_file(world):
    repos, other = world
    an_update_with_every_kind_of_change(repos, other)
    unrelated_work(repos)
    before = state_of(repos)
    held = []

    def handler(tail, run):
        if tail[0] != "merge":
            return run()
        with locked_file(repos.custom / LIBRARY):  # another program opens it after the check, while the update writes
            held.append(1)
            return run()

    outcome, runner = pull_with(repos, handler)
    assert held == [1]
    assert outcome.kind == gitsync.UPDATE_FAILED and not outcome.ok and outcome.level == Severity.ERROR
    assert outcome.text == gittexts.update_undone_in_use([LIBRARY]) and outcome.files == (LIBRARY,)
    assert state_of(repos) == before  # the branch, Git's list, every file and folder, the user's own work
    assert not (repos.custom / "3DModels/new_folder").exists() and not (repos.custom / "3DModels/added.step").exists()
    assert (repos.custom / "3DModels/old.step").read_text(encoding="utf-8") == "old\n"
    assert "merge --abort" not in [" ".join(call[:2]) for call in runner.calls]  # no merge was in progress


def test_a_file_still_held_while_the_update_is_undone_is_named_and_nothing_claims_all_is_well(world):
    repos, other = world
    an_update_with_every_kind_of_change(repos, other)
    unrelated_work(repos)
    before_head = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    added = "3DModels/added.step"
    lock = contextlib.ExitStack()

    def handler(tail, run):
        if tail[0] != "merge":
            return run()
        with open(repos.custom / LIBRARY, "rb"):  # another program looks at the library: Git cannot replace it and stops
            done = run()
        lock.enter_context(locked_file(repos.custom / added))  # and one holds a file Git has written
        return done

    try:
        outcome, _runner = pull_with(repos, handler)
    finally:
        lock.close()
    assert outcome.kind == gitsync.UPDATE_HALFWAY and not outcome.ok and outcome.level == Severity.ERROR
    assert outcome.files == (added,)
    assert outcome.text == (
        f"The update stopped halfway and these files could not be put back: {added}. "
        "Close the programs that use them, then press Git > Pull again."
    )
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == before_head  # the branch never moved
    assert not (repos.custom / "3DModels/new_folder").exists()
    assert (repos.custom / "3DModels/old.step").read_text(encoding="utf-8") == "old\n"
    assert (repos.custom / "my_notes.txt").read_text(encoding="utf-8") == "untracked\n"
    assert (repos.custom / "Symbols/Atomic_Connector_Audio.kicad_sym").read_bytes().endswith(b"; my edit\n")
    outcome, _runner = pull_with(repos)  # the sentence is true: with the programs closed, Pull goes on (22-REVIEW-2 WR-01)
    assert outcome.kind == gitsync.PULLED and added in outcome.files, outcome.text


def a_second_update(repos, other, *, both):
    """News on the remote (a changed library, an added model), with a commit of this computer when both sides changed something."""
    an_update_with_every_kind_of_change(repos, other)
    if both:
        commit_file(repos, repos.custom, "3DModels/mine.step", b"m\n", "Mine")
    return other.change({LIBRARY: (repos.custom / LIBRARY).read_bytes() + b"\n; again\n", "3DModels/added_two.step": "two\n"},
                        message="Again")


@pytest.mark.parametrize("both", [False, True], ids=["move forward", "combine"])
def test_a_finished_update_is_never_taken_back_and_what_changed_since_stays_and_is_named(world, both):
    """Changed in 22-28: the branch moves only when everything is written, so a difference after it is somebody's own work."""
    repos, other = world
    tip = a_second_update(repos, other, both=both)
    before = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    unrelated_work(repos)
    if not both:  # a staged file is the user's own work too (a combine refuses while one exists)
        repos.git(repos.custom, "add", "--", "Symbols/Atomic_Connector_Audio.kicad_sym")

    def somebody_works():
        (repos.custom / LIBRARY).write_bytes(b"saved by somebody\n")
        (repos.custom / "3DModels/added_two.step").unlink()

    outcome, runner = pull_with(repos, after_merge(somebody_works, code=1))
    assert outcome.kind == gitsync.PULLED and outcome.ok and outcome.level == Severity.SUCCESS
    assert outcome.note == gittexts.UPDATE_WARNING + " " + (
        f"3DModels/added_two.step, {LIBRARY} changed on this computer while the update ran. Your version stays and is not "
        f"committed yet. It may miss what came from {HOST}. Check it before you commit it (Git > Commit Changes...)."
    )
    head = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    assert (parents_of(repos) == [before, tip]) if both else (head == tip)
    assert (repos.custom / LIBRARY).read_bytes() == b"saved by somebody\n"
    assert not (repos.custom / "3DModels/added_two.step").exists()
    status = repos.git(repos.custom, "status", "--porcelain=v1", "--untracked-files=no").splitlines()
    assert f" M {LIBRARY}" in status and " D 3DModels/added_two.step" in status  # changes that are not committed
    assert (repos.custom / "my_notes.txt").read_text(encoding="utf-8") == "untracked\n"
    assert (repos.custom / "my_folder" / "draft.step").read_text(encoding="utf-8") == "draft\n"
    assert not any(call[0] in ("update-ref", "reset", "checkout") for call in runner.calls)


@pytest.mark.parametrize("broken", [False, True], ids=["undone", "Git's list cannot be put back"])
@pytest.mark.parametrize("both", [False, True], ids=["move forward", "combine"])
def test_an_update_that_stopped_right_before_the_branch_moved_is_undone(world, both, broken):
    """Every file and Git's list of files hold the update, but the branch does not: Git was ended in that instant."""
    repos, other = world
    a_second_update(repos, other, both=both)
    unrelated_work(repos)
    before = state_of(repos)

    def handler(tail, run):
        if tail[0] == "reset" and broken:
            return subprocess.CompletedProcess(tail, 1, b"", b"error: injected\n")
        done = run()
        if tail[:2] == ["merge", "--ff-only"]:
            repos.git(repos.custom, "update-ref", "refs/heads/main", before[0])
            return failed(done)
        return done

    outcome, runner = pull_with(repos, handler)
    resets = [call for call in runner.calls if call[0] == "reset"]
    reset = resets[0]
    assert len(resets) == (4 if broken else 1)  # tried again for a moment: another Git program may hold the list
    assert reset[:3] == ["reset", "-q", before[0]]  # the recorded commit, never HEAD, and never a hard reset
    assert not any(call[0] in ("update-ref", "checkout") for call in runner.calls)
    if not broken:
        assert outcome.kind == gitsync.UPDATE_FAILED and outcome.text == gittexts.PULL_UNDONE
        assert state_of(repos) == before
        return
    assert outcome.kind == gitsync.UPDATE_HALFWAY and not outcome.ok and outcome.level == Severity.ERROR
    assert outcome.files and all(name in outcome.text for name in outcome.files)
    text = outcome.text.lower()
    assert "halfway" in text and "nothing was changed" not in text and "was undone" not in text
    assert state_of(repos)[1] == before[1]  # the files themselves are back, and the user's own work was never touched


@pytest.mark.parametrize("both", [False, True], ids=["move forward", "combine"])
def test_the_same_runner_without_the_damage_gives_the_success_and_the_warning(world, both):
    repos, other = world
    if both:
        mine_and_theirs(repos, other)
    else:
        other.change({"3DModels/theirs.step": "t\n"})
    outcome, runner = pull_with(repos, after_merge(lambda: None))
    assert outcome.kind == gitsync.PULLED and outcome.ok and outcome.level == Severity.SUCCESS
    assert outcome.note == gittexts.UPDATE_WARNING
    assert "error: injected" in outcome.output
    assert not any(call[0] in ("update-ref", "reset", "checkout") for call in runner.calls)  # nothing is undone
    assert (repos.custom / "3DModels/theirs.step").is_file()


def test_a_commit_another_program_made_meanwhile_is_never_moved_and_the_update_under_it_stays(world):
    repos, other = world
    tip = other.change({"3DModels/theirs.step": "t\n"})
    unrelated_work(repos)
    state = {}

    def somebody_works():
        (repos.custom / "3DModels/theirs.step").write_text("saved by somebody\n", encoding="utf-8")
        repos.git(repos.custom, "commit", "--allow-empty", "-m", "Made by another program")
        state["head"] = repos.git(repos.custom, "rev-parse", "HEAD").strip()

    outcome, runner = pull_with(repos, after_merge(somebody_works))
    assert outcome.kind == gitsync.PULLED and "3DModels/theirs.step changed on this computer" in outcome.note
    assert (outcome.ahead, outcome.behind, outcome.tip) == (1, 0, tip)  # that commit waits to be pushed
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == state["head"]  # that commit is where its owner left it
    assert not any(call[0] == "update-ref" for call in runner.calls)
    assert (repos.custom / "3DModels/theirs.step").read_text(encoding="utf-8") == "saved by somebody\n"
    assert (repos.custom / "my_notes.txt").read_text(encoding="utf-8") == "untracked\n"


def test_another_git_program_holding_custom_is_reported_and_nothing_changes(world):
    repos, other = world
    other.change({"3DModels/theirs.step": "t\n"})
    unrelated_work(repos)
    lock = Path(repos.git(repos.custom, "rev-parse", "--path-format=absolute", "--git-path", "index.lock").strip())
    lock.write_text("", encoding="utf-8")
    try:
        before = state_of(repos)
        outcome, _runner = pull_with(repos)
        assert outcome.kind == gitsync.UPDATE_FAILED
        assert outcome.text == "Another program is using Custom right now. Nothing was changed. Close it (or wait a few minutes), then try again."
        assert state_of(repos) == before
    finally:
        lock.unlink()


# -- the user's own scripts (hooks) -----------------------------------------------------------------------------------------


def test_a_post_merge_script_that_fails_does_not_change_a_combine_either(world):
    repos, other = world
    mine, theirs = mine_and_theirs(repos, other)
    write_hook(repos, repos.custom, "post-merge", "#!/bin/sh\necho 'the script failed' >&2\nexit 1\n")
    outcome, runner = pull_with(repos)
    assert outcome.kind == gitsync.PULLED and outcome.note == ""
    assert parents_of(repos) == [mine, theirs]
    assert not any(call[0] in ("update-ref", "reset", "checkout") for call in runner.calls)


@pytest.mark.parametrize("hook", ["pre-merge-commit", "commit-msg"])
def test_a_script_that_refuses_the_combining_commit_is_asked_before_custom_is_touched(world, hook):
    """Changed in 22-28: the commit is made in a folder outside Custom, so a refusal leaves nothing to undo or to abort."""
    repos, other = world
    mine, _theirs = mine_and_theirs(repos, other)
    write_hook(
        repos, repos.custom, hook,
        f"#!/bin/sh\n[ -f '{LIBRARY}' ] && [ -f 3DModels/theirs.step ] && echo 'all files are here' >&2\necho 'not now' >&2\nexit 1\n",
    )
    unrelated_work(repos)
    before = snapshot(repos)
    told = []
    outcome, runner = pull_with(repos, on_apply=lambda: told.append(1))
    assert outcome.kind == gitsync.UPDATE_FAILED and outcome.text == gittexts.PULL_FAILED_UNCHANGED
    assert any("not now" in line for line in outcome.output)
    assert any("all files are here" in line for line in outcome.output)  # the script can look at the combined files
    assert told == []  # not even the writing stage was reached
    assert snapshot(repos) == before and repos.git(repos.custom, "rev-parse", "HEAD").strip() == mine
    assert not any(call[:2] in (["merge", "--abort"], ["merge", "--ff-only"]) for call in runner.calls)
    assert len(repos.git(repos.custom, "worktree", "list").splitlines()) == 1  # the folder is gone again


def test_the_scripts_for_the_combining_commit_run_and_can_change_its_message(world):
    repos, other = world
    mine, theirs = mine_and_theirs(repos, other)
    write_hook(repos, repos.custom, "commit-msg", "#!/bin/sh\necho 'Added by a script' >> \"$1\"\n")
    outcome, _runner = pull_with(repos)
    assert outcome.kind == gitsync.PULLED and parents_of(repos) == [mine, theirs]
    body = repos.git(repos.custom, "log", "-1", "--format=%B")
    assert body.startswith(f"Combine changes from {HOST}") and "Added by a script" in body


def test_a_script_in_a_folder_of_custom_that_is_not_committed_can_still_refuse(world):
    """22-REVIEW-2 IN-01: the folder of a combine does not hold it, and the script was passed over without a word."""
    repos, other = world
    mine, _theirs = mine_and_theirs(repos, other)
    (repos.custom / ".hooks").mkdir()
    (repos.custom / ".hooks/commit-msg").write_bytes(b"#!/bin/sh\necho 'not now' >&2\nexit 1\n")
    repos.git(repos.custom, "config", "core.hooksPath", ".hooks")
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.UPDATE_FAILED and any("not now" in line for line in outcome.output)
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == mine


def test_both_sides_are_combined_where_git_trusts_custom_only_through_a_setting(world, tmp_path):
    """22-REVIEW-2 WR-03: on a network share the user lists Custom in safe.directory; the folder of a combine is not listed."""
    repos, other = world
    mine, theirs = mine_and_theirs(repos, other)
    settings = tmp_path / "gitconfig"
    settings.write_text(f"[safe]\n\tdirectory = {repos.custom.resolve().as_posix()}\n", encoding="utf-8")

    def runner(argv, *, env, **kwargs):
        # Git's own switch that plays another owner
        return subprocess.run(argv, env={**env, "GIT_TEST_ASSUME_DIFFERENT_OWNER": "1", "GIT_CONFIG_GLOBAL": str(settings)}, **kwargs)

    git, _runner = injected_git()
    outcome = gitsync.pull(repos.parent, git=dataclasses.replace(git, runner=runner))
    assert outcome.kind == gitsync.PULLED and parents_of(repos) == [mine, theirs], outcome.output
    assert len(repos.git(repos.custom, "worktree", "list").splitlines()) == 1


def test_new_files_follow_the_rules_for_line_ends_that_come_with_them(tmp_path):
    """22-REVIEW-2 WR-04: they were written while the old .gitattributes still applied."""
    repos = make_superproject(tmp_path / "world", autocrlf=True)
    bare = make_remote_for(repos, shared=True)
    other = second_clone(repos, bare)
    other.change({".gitattributes": "*.kicad_sym text\n"})
    assert run_pull(repos).kind == gitsync.PULLED
    other.change({".gitattributes": "*.kicad_sym text\n*.step -text\n", "3DModels/new.step": b"one\ntwo\n"})
    assert run_pull(repos).kind == gitsync.PULLED
    assert (repos.custom / "3DModels/new.step").read_bytes() == b"one\ntwo\n"
    assert repos.git(repos.custom, "status", "--porcelain").strip() == ""


def test_a_failed_move_forward_never_aborts_a_merge_that_is_not_there(world):
    repos, other = world
    other.change({"3DModels/theirs.step": "t\n"})
    with_lock = []

    def handler(tail, run):
        if tail[0] != "merge":
            return run()
        with locked_file(repos.custom / LIBRARY):
            with_lock.append(1)
            return run()

    other.change({LIBRARY: (repos.custom / LIBRARY).read_bytes() + b"\n; theirs\n"}, message="Library")
    outcome, runner = pull_with(repos, handler)
    assert outcome.kind == gitsync.UPDATE_FAILED
    assert [call for call in runner.calls if call[:2] == ["merge", "--abort"]] == []


# -- only the spelling of a name changes, and a file becomes a folder or the reverse (WR-04) ---------------------------------


def respelled(repos, other, *, content=None):
    """Another computer gives a model another letter case; returns (old path, new path, new content)."""
    old, new = "3DModels/lm324n.step", "3DModels/LM324N.step"
    other.change({old: "model\n"}, message="A model")
    assert run_pull(repos).kind == gitsync.PULLED
    repos.git(other.folder, "mv", old, new)
    if content is not None:
        other.write(new, content)
    other.commit("Another spelling")
    other.push()
    return old, new, (content or "model\n").encode("utf-8")


def names_in(folder):
    return sorted(path.name for path in folder.iterdir())


@pytest.mark.parametrize("both", [False, True], ids=["move forward", "combine"])
@pytest.mark.parametrize("content", [None, "another model\n"], ids=["same content", "new content"])
def test_a_rename_by_letter_case_only_is_taken_over_with_the_new_spelling(world, both, content):
    repos, other = world
    old, new, data = respelled(repos, other, content=content)
    if both:
        commit_file(repos, repos.custom, "3DModels/mine.step", b"m\n", "Mine")
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.PULLED and outcome.note == ""
    assert "LM324N.step" in names_in(repos.custom / "3DModels") and "lm324n.step" not in names_in(repos.custom / "3DModels")
    assert (repos.custom / new).read_bytes() == data
    assert repos.git(repos.custom, "status", "--porcelain=v1", "--untracked-files=all").strip() == ""
    assert run_pull(repos).kind == gitsync.NOTHING_TO_PULL


@pytest.mark.parametrize("content", [None, "another model\n"], ids=["same content", "new content"])
def test_the_undo_of_a_rename_by_letter_case_gives_the_old_spelling_back(world, content):
    repos, other = world
    old, _new, _data = respelled(repos, other, content=content)
    other.change({LIBRARY: (repos.custom / LIBRARY).read_bytes() + b"\n; theirs\n"}, message="Library")
    unrelated_work(repos)
    before = state_of(repos)
    with open(repos.custom / LIBRARY, "rb"):  # Git cannot replace the library: it stops after it wrote the model
        outcome = run_pull(repos)
    assert outcome.kind == gitsync.UPDATE_FAILED and outcome.files == (LIBRARY,)
    assert state_of(repos) == before
    assert "lm324n.step" in names_in(repos.custom / "3DModels")


@pytest.mark.parametrize("moment", ["before the update", "after Git wrote it"])
def test_a_save_of_the_respelled_file_is_kept(world, moment):
    repos, other = world
    old, new, _data = respelled(repos, other)
    other.change({LIBRARY: (repos.custom / LIBRARY).read_bytes() + b"\n; theirs\n", "3DModels/extra.step": "e\n"},
                 message="Library")

    def handler(tail, run):
        if tail[0] != "merge":
            return run()
        if moment == "before the update":
            (repos.custom / old).write_bytes(b"saved\n")
            return run()
        with open(repos.custom / LIBRARY, "rb"):
            done = run()
        (repos.custom / new).write_bytes(b"saved\n")
        return done

    outcome, _runner = pull_with(repos, handler)
    assert (repos.custom / new).read_bytes() == b"saved\n"
    assert not outcome.ok and [name.casefold() for name in outcome.files] == [old.casefold()]
    assert outcome.kind == (gitsync.UNCOMMITTED if moment == "before the update" else gitsync.UPDATE_FAILED)


def test_an_edit_that_is_not_committed_still_stops_a_rename_by_letter_case(world):
    repos, other = world
    old, _new, _data = respelled(repos, other)
    (repos.custom / old).write_bytes(b"my edit\n")
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.UNCOMMITTED and outcome.files == (old,)
    assert snapshot(repos) == before


def test_a_folder_renamed_by_letter_case_only_is_taken_over(world):
    repos, other = world
    other.change({"3DModels/set/a.step": "a\n", "3DModels/set/b.step": "b\n"}, message="A set")
    assert run_pull(repos).kind == gitsync.PULLED
    repos.git(other.folder, "mv", "3DModels/set", "3DModels/between")
    repos.git(other.folder, "mv", "3DModels/between", "3DModels/Set")
    other.commit("Another spelling")
    other.push()
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.PULLED and outcome.note == ""
    assert "Set" in names_in(repos.custom / "3DModels") and names_in(repos.custom / "3DModels/Set") == ["a.step", "b.step"]
    assert repos.git(repos.custom, "status", "--porcelain=v1", "--untracked-files=all").strip() == ""


@pytest.mark.parametrize("stops", [False, True], ids=["finished", "undone"])
@pytest.mark.parametrize("to_folder", [False, True], ids=["folder to file", "file to folder"])
def test_a_file_that_becomes_a_folder_and_the_reverse(world, to_folder, stops):
    repos, other = world
    other.change({"3DModels/one": "a file\n", "3DModels/two/x.step": "x\n", "3DModels/two/y.step": "y\n"}, message="Both")
    assert run_pull(repos).kind == gitsync.PULLED
    files = {LIBRARY: (repos.custom / LIBRARY).read_bytes() + b"\n; theirs\n"}
    if to_folder:
        repos.git(other.folder, "rm", "-q", "3DModels/one")
        files["3DModels/one/z.step"] = "z\n"
    else:
        repos.git(other.folder, "rm", "-q", "-r", "3DModels/two")
        files["3DModels/two"] = "now a file\n"
    other.change(files, message="Swap")
    before = state_of(repos)
    if stops:
        with open(repos.custom / LIBRARY, "rb"):
            outcome = run_pull(repos)
        assert outcome.kind == gitsync.UPDATE_FAILED and outcome.files == (LIBRARY,), outcome.text
        assert state_of(repos) == before
        return
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.PULLED and outcome.note == ""
    assert (repos.custom / "3DModels/one/z.step").is_file() if to_folder else (repos.custom / "3DModels/two").is_file()
    assert repos.git(repos.custom, "status", "--porcelain=v1", "--untracked-files=all").strip() == ""


def test_a_file_the_ignore_rules_hide_in_a_folder_that_becomes_a_file_stops_the_pull(world):
    repos, other = world
    other.change({"3DModels/two/x.step": "x\n"}, message="A folder")
    assert run_pull(repos).kind == gitsync.PULLED
    (repos.custom / "3DModels/two/mine.bak").write_bytes(b"mine\n")
    repos.git(other.folder, "rm", "-q", "-r", "3DModels/two")
    other.change({"3DModels/two": "now a file\n"}, message="A file")
    before = snapshot(repos)
    outcome = run_pull(repos)
    assert outcome.kind == gitsync.UNCOMMITTED and outcome.files == ("3DModels/two/mine.bak",)
    assert snapshot(repos) == before


# -- files Git LFS keeps elsewhere (WR-05) ------------------------------------------------------------------------------------

POINTER = "version https://git-lfs.github.com/spec/v1\noid sha256:" + "0" * 64 + "\nsize 123456\n"


@pytest.mark.parametrize("both", [False, True], ids=["move forward", "combine"])
@pytest.mark.parametrize("way", ["added", "changed", "deleted", "setting only"])
def test_an_update_with_files_git_lfs_keeps_elsewhere_is_refused_before_the_first_write(world, way, both):
    """No git-lfs program is needed here: Git would write the short text in place of the model either way."""
    repos, other = world
    model = "3DModels/big.step"
    if way in ("changed", "deleted"):  # the model came before this computer used the app: its real content is on the disk
        other.change({model: POINTER}, message="A model in LFS")
        repos.git(repos.custom, "fetch", "origin")
        repos.git(repos.custom, "merge", "--ff-only", "origin/main")
    if way == "setting only":
        git_attributes = Path(repos.git(repos.custom, "rev-parse", "--path-format=absolute", "--git-path", "info/attributes").strip())
        git_attributes.parent.mkdir(parents=True, exist_ok=True)
        git_attributes.write_text("*.step filter=lfs\n", encoding="utf-8", newline="\n")
        files, delete = {model: "not a pointer\n"}, []
    else:
        files = {} if way == "deleted" else {model: POINTER.replace("123456", "654321")}
        delete = [model] if way == "deleted" else []
    other.change({**files, "3DModels/plain.step": "plain\n"}, delete=delete, message="News")
    if both:
        commit_file(repos, repos.custom, "notes_of_mine.txt", b"m\n", "Mine")
    before = snapshot(repos)
    told = []
    outcome = run_pull(repos, on_apply=lambda: told.append(1))
    named = (model, "3DModels/plain.step") if way == "setting only" else (model,)
    assert outcome.kind == gitsync.LFS_FILES and not outcome.ok and outcome.level == Severity.ERROR and outcome.files == named
    assert outcome.text == (
        "Nothing was changed. The update holds files that Git LFS (Git's storage for large files) keeps elsewhere, and this "
        f"app cannot download them: {', '.join(named)}. "
        "Pull with a Git tool outside this app (for example GitHub Desktop), then press Git > Check Remote."
    )
    assert told == [] and snapshot(repos) == before
