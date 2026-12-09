"""However an undo of a commit ends, the next step of the user works (plan 22-31).

The app's own undo runs in a process of its own and is really ended at one exact moment, in the way of test_pull_cut_off.py:
the app alone (Git finishes its step by itself) or every process of it. No branch and no remote names the new commit then.
The next step is the same undo, a Pull, a commit or the undo of another commit. The judge: it works, no file Git had only begun
is ever taken for the user's, and what the user saved in between is on the disk.
"""

import os
import sys
import time

import gitfixtures
import pytest
import test_pull_cut_off as cut
from gitfixtures import commit_file, requires_git
from test_git_undo import UndoWorld
from test_pull_cut_off import (
    BEFORE_THE_BRANCH_MOVES, BETWEEN, HALF_A_FILE, OWN, TEN_MINUTES, WHILE_COMBINING, WHILE_GIT_ADDS, WHILE_GIT_REPLACES,
)
from test_pull_user_files import ADDED, CHANGED, DELETED, NEW_TRIGGER, SAVED, TRIGGER

from kicad_lib_manager import gitsync, gitundo, pullfiles

pytestmark = [
    pytest.mark.slow, requires_git,
    pytest.mark.skipif(sys.platform != "win32", reason="the process tree is ended through a Windows job object"),
]

OTHER = "Symbols/Atomic_Other.kicad_sym"
GOES = {ADDED, OTHER, NEW_TRIGGER}  # the files the undo removes
WHILE_COMMITTING = WHILE_COMBINING  # the same script of the user runs for both commits


@pytest.fixture
def world(tmp_path, tmp_path_factory, monkeypatch):
    world = UndoWorld(tmp_path / "world", tmp_path_factory)
    world.tip = world.earlier  # what the undo writes: `hold` takes the half of a file from it
    monkeypatch.setattr(cut, "NEW_TRIGGER", DELETED)  # the file Git adds first is the one that comes back
    call = f"gitundo.undo_commit(root, {world.news!r}, git=gitsync.SyncGit(git))"
    child = cut.CHILD.replace("import gitops, gitsync", "import gitops, gitsync, gitundo")
    monkeypatch.setattr(cut, "CHILD", child.replace("gitsync.pull(root, git=gitsync.SyncGit(git, allow_file=True))", call))
    assert call in cut.CHILD
    return world


def note(world: UndoWorld):
    return gitfixtures.git_path(world.repos, world.custom, pullfiles._UNDO_NOTE)


def time_passes(world: UndoWorld) -> None:
    cut.time_passes(world)
    if note(world).exists():
        then = time.time() - TEN_MINUTES
        os.utime(note(world), (then, then))


def check_undone(world: UndoWorld, outcome, kept: dict[str, bytes] | None = None) -> None:
    """The undo is complete: the earlier files, one commit on top, and nothing left but the user's own."""
    kept = kept or {}
    assert outcome.kind == gitsync.UNDONE, (outcome.text, outcome.output, sorted(world.status()))
    assert world.repos.git(world.custom, "rev-list", "--parents", "-n", "1", "HEAD").split()[1:] == [world.before]
    assert world.files_of_the_update() == {**world.earlier_files, **kept}
    check_clean(world, OWN | set(kept))


def check_clean(world: UndoWorld, left: set[str]) -> None:
    assert world.status() == left
    for rel, data in world.own.items():
        assert (world.custom / rel).read_bytes() == data
    assert cut.locks(world) == [] and not note(world).exists()


ENDS = [
    (WHILE_COMMITTING, True), (WHILE_GIT_ADDS, False), (WHILE_GIT_ADDS, True), (BETWEEN, False), (WHILE_GIT_REPLACES, True),
    (HALF_A_FILE, True), (BEFORE_THE_BRANCH_MOVES, True),
]


@pytest.mark.parametrize("moment, tree", ENDS, ids=[f"{moment}-{'tree' if tree else 'app'}".replace(" ", "_") for moment, tree in ENDS])
def test_the_same_undo_again_finishes_it(world, moment, tree):
    cut.cut_off(world, moment, tree=tree)
    time_passes(world)
    check_undone(world, world.undo())


def test_git_goes_on_alone_and_the_undo_is_complete(world):
    """Only the app ended, in the last step: Git finished it. The note that stays says nothing any more."""
    cut.cut_off(world, WHILE_GIT_REPLACES, tree=False)
    assert world.files_of_the_update() == world.earlier_files and world.status() == OWN
    assert world.head() != world.before and note(world).exists()
    assert gitundo.plan_undo(world.repos.parent, world.news).kind == gitundo.ALREADY_UNDONE
    again = gitundo.undo_commit(world.repos.parent, world.head(), git=gitfixtures.sync_git())
    assert again.kind == gitsync.UNDONE
    assert world.files_of_the_update() == world.old_files
    check_clean(world, OWN)


@pytest.mark.parametrize("moment", [WHILE_GIT_REPLACES, HALF_A_FILE, BEFORE_THE_BRANCH_MOVES])
def test_a_pull_puts_a_cut_off_undo_back_and_goes_on(world, moment):
    """The Pull brings a file that has nothing to do with it. The half-written library must not be left as the user's work."""
    world.repos.git(world.other.folder, "reset", "-q", "--hard", "origin/main")
    world.other.change({"3DModels/news.step": "news\n"}, message="More news")
    cut.cut_off(world, moment, tree=True)
    outcome = cut.pull(world)  # a moment later: nobody can know yet whether Git still works
    assert outcome.text.startswith("Another program is using Custom right now.") and cut.locks(world)
    time_passes(world)
    outcome = cut.pull(world)
    assert outcome.kind == gitsync.PULLED, (outcome.text, sorted(world.status()))
    assert (world.custom / "3DModels/news.step").read_bytes() == b"news\n"
    # every file the undo had replaced or removed is as before it; the one it brought back is there too, and harms nobody
    assert world.files_of_the_update() == {**world.old_files, DELETED: world.earlier_files[DELETED]}
    assert world.status() == OWN | {DELETED} and cut.locks(world) == []
    outcome = gitundo.undo_commit(world.repos.parent, world.news, git=gitfixtures.sync_git())
    assert outcome.kind == gitsync.UNDONE, outcome.text
    assert world.files_of_the_update() == world.earlier_files
    check_clean(world, OWN)


def test_a_commit_never_takes_half_an_undo(world):
    cut.cut_off(world, HALF_A_FILE, tree=True)
    time_passes(world)
    outcome = cut.commit_all(world)
    assert [issue.code for issue in outcome.issues] == ["commit.cut_off"] and world.head() == world.before
    assert "the undo of a commit was cut off while it wrote" in outcome.issues[0].text
    assert "Open Git > History... and undo that commit again, or commit without these files." in outcome.issues[0].text
    assert cut.commit_all(world, only={"my_notes.txt"}).committed and cut.locks(world) == []
    assert world.files_of_the_update() == {**world.old_files, DELETED: world.earlier_files[DELETED]}
    assert world.status() == {"notes/kept.txt", DELETED}
    outcome = world.undo()  # the first half of the sentence still works, on top of the new commit
    assert outcome.kind == gitsync.UNDONE, outcome.text
    assert world.files_of_the_update() == world.earlier_files and world.status() == {"notes/kept.txt"}


def test_what_the_user_saves_after_the_cut_stays(world):
    """A library edited since: named and never touched, by the next undo and by a commit of another file."""
    cut.cut_off(world, HALF_A_FILE, tree=True)
    world.act(CHANGED, "save")
    time_passes(world)
    outcome = world.undo()
    assert outcome.kind == gitsync.UNCOMMITTED and outcome.files == (CHANGED,)
    assert (world.custom / CHANGED).read_bytes() == SAVED and world.head() == world.before
    assert cut.commit_all(world, only={CHANGED}).issues[0].code != "commit.cut_off"  # it is the user's: no part of the undo
    assert (world.custom / CHANGED).read_bytes() == SAVED


def test_another_undo_after_the_cut(world):
    """The user undoes another commit next: the files of the first one go back first, and its lock goes."""
    mine = commit_file(world.repos, world.custom, "3DModels/mine.step", b"mine\n", "Mine")
    world.before = world.head()
    cut.cut_off(world, HALF_A_FILE, tree=True)
    world.repos.git(world.custom, "config", "core.longpaths", "true")  # nothing of ours: the list stays locked meanwhile
    time_passes(world)
    outcome = gitundo.undo_commit(world.repos.parent, mine, git=gitfixtures.sync_git())
    assert outcome.kind == gitsync.UNCOMMITTED and DELETED in outcome.text  # the file that came back waits for a commit
    assert world.head() == world.before
    check_undone(world, world.undo())
    outcome = gitundo.undo_commit(world.repos.parent, mine, git=gitfixtures.sync_git())
    assert outcome.kind == gitsync.UNDONE and not (world.custom / "3DModels/mine.step").exists()


@pytest.mark.parametrize("before", ["drop_left_over", "read-tree"])
def test_the_undo_that_puts_a_cut_off_one_right_can_be_cut_off_too(world, before):
    cut.cut_off(world, HALF_A_FILE, tree=True)
    time_passes(world)
    with cut.app(world, before) as (_child, job, reached):
        cut.wait_for(reached.exists, before)
        job.end()
        cut.wait_for(lambda: job.active() == 0, "the second undo ended")
    time_passes(world)
    check_undone(world, world.undo())


def test_the_library_goes_back_with_the_line_ends_it_had(world):
    """Written by the app with Unix line ends where Git checks out Windows ones: with the other ones Git would call it changed."""
    world.repos.git(world.custom, "config", "core.autocrlf", "true")
    for rel in (CHANGED, TRIGGER):
        (world.custom / rel).write_bytes(world.old_files[rel])
    time.sleep(1.1)  # Git notes the length of a file only when it was not written in the same moment
    world.repos.git(world.custom, "add", "--", CHANGED, TRIGGER)
    cut.cut_off(world, HALF_A_FILE, tree=True)
    time_passes(world)
    assert cut.commit_all(world, only={"my_notes.txt"}).committed
    assert b"\r" not in world.old_files[CHANGED] and (world.custom / CHANGED).read_bytes() == world.old_files[CHANGED]
    assert world.status() == {"notes/kept.txt", DELETED}


def test_a_lock_of_a_later_step_does_not_wake_an_old_note(world):
    """The undo was cut off before it replaced anything; the user then deleted a file, and a Git step of a day later was cut off."""
    cut.cut_off(world, BETWEEN, tree=False)
    assert note(world).exists() and not cut.locks(world)
    then = time.time() - 90_000
    os.utime(note(world), (then, then))
    world.act(TRIGGER, "delete")
    gitfixtures.git_path(world.repos, world.custom, "index.lock").write_bytes(b"")
    cut.time_passes(world)
    outcome = cut.commit_all(world, only={TRIGGER})
    assert outcome.committed, outcome.issues
    assert not (world.custom / TRIGGER).exists()
