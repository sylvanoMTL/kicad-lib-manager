"""Git > Pull against real local bare repositories (Phase 22-16, slow): the move forward, and everything that must stop it.

Another computer is a second working copy of the linked bare repository (gitfixtures.second_clone): its commits are what
a Pull brings. No process leaves the machine: Git reaches the remote through `url.<folder>.insteadOf`, with the test-only
permission for local addresses. Every refusal proves HEAD, the index and every file of Custom are as they were.
"""

import contextlib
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
    assert seen == [("merge", ["--ff-only", tip])]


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
    """A handler: the real update runs and finishes, then `action()` damages something and the app is told it failed."""

    def handler(tail, run):
        done = run()
        if tail[0] == "merge" and "--abort" not in tail:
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
    lock = contextlib.ExitStack()

    def handler(tail, run):
        done = run()
        if tail[0] == "merge":  # the update finished; another program opens a file before the undo can put it back
            lock.enter_context(locked_file(repos.custom / LIBRARY))
            return failed(done)
        return done

    try:
        outcome, _runner = pull_with(repos, handler)
    finally:
        lock.close()
    assert outcome.kind == gitsync.UPDATE_HALFWAY and not outcome.ok and outcome.level == Severity.ERROR
    assert outcome.files == (LIBRARY,)
    assert outcome.text == (
        f"The update stopped halfway and these files could not be put back: {LIBRARY}. "
        "Close the programs that use them, then press Git > Pull again."
    )
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == before_head  # the branch is back
    assert not (repos.custom / "3DModels/new_folder").exists() and not (repos.custom / "3DModels/added.step").exists()
    assert (repos.custom / "my_notes.txt").read_text(encoding="utf-8") == "untracked\n"
    assert (repos.custom / "Symbols/Atomic_Connector_Audio.kicad_sym").read_bytes().endswith(b"; my edit\n")


@pytest.mark.parametrize("both", [False, True], ids=["move forward", "combine"])
def test_failure_after_the_branch_moved(world, both):
    repos, other = world
    if both:
        an_update_with_every_kind_of_change(repos, other)
        mine = commit_file(repos, repos.custom, "3DModels/mine.step", b"m\n", "Mine")
        other.change({"3DModels/their_second.step": "second\n", LIBRARY: (repos.custom / LIBRARY).read_bytes() + b"\n; again\n"},
                     message="More")
        before_commit = mine
    else:
        an_update_with_every_kind_of_change(repos, other)
        before_commit = repos.git(repos.custom, "rev-parse", "HEAD").strip()
        # the update above was pulled; a second one is what fails
        other.change({LIBRARY: (repos.custom / LIBRARY).read_bytes() + b"\n; again\n", "3DModels/added_two.step": "two\n"},
                     delete=["3DModels/added.step"], message="Again")
    unrelated_work(repos)
    if not both:  # a staged file is the user's own work too (a combine refuses while one exists)
        repos.git(repos.custom, "add", "--", "Symbols/Atomic_Connector_Audio.kicad_sym")
    before = state_of(repos)

    def damage():
        (repos.custom / LIBRARY).write_bytes(b"damaged by something else\n")
        (repos.custom / "3DModels/added_two.step" if not both else repos.custom / "3DModels/their_second.step").unlink()

    outcome, runner = pull_with(repos, after_merge(damage))
    assert outcome.kind == gitsync.UPDATE_FAILED and not outcome.ok
    assert outcome.text == gittexts.PULL_UNDONE
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == before_commit  # the user's commits keep their ids
    assert state_of(repos) == before
    assert repos.git(repos.custom, "symbolic-ref", "HEAD").strip() == "refs/heads/main"
    assert repos.git(repos.custom, "ls-files", "-u").strip() == ""
    assert (repos.custom / "my_notes.txt").read_text(encoding="utf-8") == "untracked\n"
    assert (repos.custom / "my_folder" / "draft.step").read_text(encoding="utf-8") == "draft\n"
    assert any(call[0] == "update-ref" for call in runner.calls)  # the branch had moved and was moved back
    assert not any(call[0] in ("reset", "checkout") and "--hard" in call for call in runner.calls)


@pytest.mark.parametrize("step", ["update-ref", "reset", "checkout"])
@pytest.mark.parametrize("both", [False, True], ids=["move forward", "combine"])
def test_a_failure_of_each_undo_step_is_told_and_never_claims_all_is_well(world, both, step):
    repos, other = world
    if both:
        an_update_with_every_kind_of_change(repos, other)
        commit_file(repos, repos.custom, "3DModels/mine.step", b"m\n", "Mine")
        other.change({"3DModels/their_second.step": "second\n", LIBRARY: (repos.custom / LIBRARY).read_bytes() + b"\n; again\n"},
                     message="More")
    else:
        an_update_with_every_kind_of_change(repos, other)
        other.change({LIBRARY: (repos.custom / LIBRARY).read_bytes() + b"\n; again\n", "3DModels/added_two.step": "two\n"},
                     message="Again")
    unrelated_work(repos)
    mine_text = (repos.custom / "Symbols/Atomic_Connector_Audio.kicad_sym").read_bytes()
    before_head = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    broken = {"update-ref": 0, "reset": 0, "checkout": 0}

    def damage():
        (repos.custom / LIBRARY).write_bytes(b"damaged by something else\n")

    def handler(tail, run):
        if tail[0] == step:  # the step does not run and Git says it failed
            broken[step] += 1
            return subprocess.CompletedProcess(tail, 1, b"", b"error: injected\n")
        return after_merge(damage)(tail, run)

    outcome, _runner = pull_with(repos, handler)
    assert broken[step] >= 1 or step == "reset"  # a move forward that adds nothing has no reset
    if broken[step] == 0:
        assert outcome.kind == gitsync.UPDATE_FAILED
    else:
        assert outcome.kind == gitsync.UPDATE_HALFWAY and not outcome.ok and outcome.level == Severity.ERROR
        text = outcome.text.lower()
        assert "halfway" in text and "nothing was changed" not in text and "was undone" not in text
        if step == "update-ref":
            assert outcome.text == gittexts.UPDATE_HALFWAY_BRANCH and outcome.files == ()
            assert repos.git(repos.custom, "rev-parse", "HEAD").strip() != before_head  # still on the newer commit, files as it holds them
            assert (repos.custom / ("3DModels/their_second.step" if both else "3DModels/added_two.step")).is_file()
        else:
            assert outcome.files and all(name in outcome.text for name in outcome.files[:5])
    # the user's own work is never touched, whatever the undo could not do
    assert (repos.custom / "my_notes.txt").read_text(encoding="utf-8") == "untracked\n"
    assert (repos.custom / "my_folder" / "draft.step").read_text(encoding="utf-8") == "draft\n"
    assert (repos.custom / "Symbols/Atomic_Connector_Audio.kicad_sym").read_bytes() == mine_text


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


def test_a_commit_another_program_made_meanwhile_is_never_moved_by_the_undo(world):
    repos, other = world
    other.change({"3DModels/theirs.step": "t\n"})
    unrelated_work(repos)
    state = {}

    def damage():
        (repos.custom / "3DModels/theirs.step").write_text("damaged\n", encoding="utf-8")
        repos.git(repos.custom, "commit", "--allow-empty", "-m", "Made by another program")
        state["head"] = repos.git(repos.custom, "rev-parse", "HEAD").strip()

    outcome, runner = pull_with(repos, after_merge(damage))
    assert outcome.kind == gitsync.UPDATE_HALFWAY and outcome.text == gittexts.UPDATE_HALFWAY_BRANCH
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == state["head"]  # that commit is where its owner left it
    assert not any(call[0] == "update-ref" for call in runner.calls)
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
        assert outcome.text == "Another program is using Custom right now. Nothing was changed. Close it (or wait a moment), then try again."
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
def test_a_script_that_refuses_the_combining_commit_is_undone_and_the_merge_is_aborted(world, hook):
    repos, other = world
    mine, _theirs = mine_and_theirs(repos, other)
    write_hook(repos, repos.custom, hook, "#!/bin/sh\necho 'not now' >&2\nexit 1\n")
    unrelated_work(repos)
    before = state_of(repos)
    outcome, runner = pull_with(repos)
    assert outcome.kind == gitsync.UPDATE_FAILED and outcome.text == gittexts.PULL_UNDONE
    assert any("not now" in line for line in outcome.output)
    assert state_of(repos) == before and repos.git(repos.custom, "rev-parse", "HEAD").strip() == mine
    assert repos.git(repos.custom, "ls-files", "-u").strip() == ""
    # Git leaves the combine open when a script stops its commit ("Not committing merge"): the abort runs, once
    assert [call[:2] for call in runner.calls if call[:2] == ["merge", "--abort"]] == [["merge", "--abort"]]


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


def test_an_abort_that_fails_leaves_a_step_open_and_the_pull_says_so_instead_of_claiming_all_is_well(world):
    repos, other = world
    mine, _theirs = mine_and_theirs(repos, other)
    write_hook(repos, repos.custom, "pre-merge-commit", "#!/bin/sh\necho 'not now' >&2\nexit 1\n")
    unrelated_work(repos)

    def handler(tail, run):
        if tail[:2] == ["merge", "--abort"]:
            return subprocess.CompletedProcess(tail, 1, b"", b"error: injected\n")
        return run()

    outcome, _runner = pull_with(repos, handler)
    assert outcome.kind == gitsync.UPDATE_HALFWAY and outcome.text == gittexts.UPDATE_HALFWAY_OPEN
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == mine  # the user's commit is where it was
    assert (repos.custom / "my_notes.txt").read_text(encoding="utf-8") == "untracked\n"
    # the way out, with the user's own tool: finish the step Git left open; nothing of the user's is lost
    repos.git(repos.custom, "merge", "--abort")
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == mine
    assert (repos.custom / "Symbols/Atomic_Connector_Audio.kicad_sym").read_bytes().endswith(b"; my edit\n")
