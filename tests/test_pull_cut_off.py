"""However a Pull ends, the next one goes on (plan 22-30, 22-REVIEW-2 CR-01, WR-01, WR-06, T-22-73, T-22-74).

Each test starts the app's own Pull in a process of its own against real local repositories, stops it at one exact moment and
really ends it there: the app alone (Git then finishes its step by itself, as after a crash or the Task Manager) or the app
with every program it started (a log-off or a power cut). Then the user goes on in the app. The judge: the next Pull ends on
the new state, with no change left in `git status` but the user's own, and what the user saved in between is on the disk.

Only processes these tests started are ended: each child lives in a Windows job object of its own.
"""

import dataclasses
import os
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from threading import Thread

import gitfixtures
import pytest
from gitfixtures import git_path, locked_file, requires_git, write_atomic_part, write_hook
from test_pull_user_files import ADDED, CHANGED, NEW_TRIGGER, SAVED, TRIGGER, World, blob

from kicad_lib_manager import gitops, gitsync, procs
from kicad_lib_manager.gitops import GitContext
from kicad_lib_manager.importer.commit_step import run_commit
from kicad_lib_manager.importer.pending import pending_commit_plan, read_pending

pytestmark = [
    pytest.mark.slow, requires_git,
    pytest.mark.skipif(sys.platform != "win32", reason="the process tree is ended through a Windows job object"),
]

OWN = {"my_notes.txt", "notes/kept.txt"}  # the user's own changes that World makes, nothing to do with the update
TEN_MINUTES = 600
REPO = Path(gitsync.__file__).resolve().parents[1]

# The moments. A word that is a Git subcommand stops the app right before it starts that step in Custom.
WHILE_COMBINING = "while the combining commit is made"
WHILE_GIT_ADDS = "while Git adds the new files"
BETWEEN = "merge"  # the new files are there, nothing is replaced yet
WHILE_GIT_REPLACES = "while Git replaces files"
HALF_A_FILE = "in the middle of writing one file"
BEFORE_THE_BRANCH_MOVES = "right before the branch moves"

CHILD = """
import sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from kicad_lib_manager import gitops, gitsync
root, git, reached, before = Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]), sys.argv[5]

def stop_before(module, name, wanted):
    real = getattr(module, name)
    def call(*args, **kwargs):
        if wanted(args):
            reached.touch()
            time.sleep(600)
        return real(*args, **kwargs)
    setattr(module, name, call)

if before == "drop_left_over":
    stop_before(gitops, before, lambda args: True)
elif before:
    stop_before(gitsync, "_apply", lambda args: args[1] == before)
gitsync.pull(root, git=gitsync.SyncGit(git, allow_file=True))
"""


def wait_for(condition, what: str, seconds: float = 60) -> None:
    until = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < until, f"this never happened: {what}"
        time.sleep(0.02)


@contextmanager
def app(world: World, before: str = ""):
    """A Pull in a process of its own, with a way to end it; yields (process, job, the file it makes at the moment)."""
    reached = world.repos.root / "reached"
    reached.unlink(missing_ok=True)
    job = procs._Job()
    argv = [sys._base_executable, "-c", CHILD, str(REPO), str(world.repos.parent), gitfixtures.GIT, str(reached), before]
    child = subprocess.Popen(
        argv, creationflags=procs._SUSPENDED | subprocess.CREATE_NO_WINDOW, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        assert job.add(int(child._handle))
        procs._resume(child)
        yield child, job, reached
    finally:
        job.end()
        wait_for(lambda: job.active() == 0, "the child ended")
        child.wait()
        job.close()


def hold(world: World, moment: str) -> str:
    """Prepare Custom so that Git waits at that moment; returns the step before which the app itself waits ("" for none)."""
    reached, go, once = (world.repos.root / name for name in ("reached", "go", "once"))
    for path in (go, once):
        path.unlink(missing_ok=True)
    wait = (
        f'if [ ! -e "{once.as_posix()}" ]; then touch "{once.as_posix()}" "{reached.as_posix()}"; '
        f'while [ ! -e "{go.as_posix()}" ]; do sleep 0.05; done; fi\n'
    )
    if moment in (WHILE_GIT_ADDS, WHILE_GIT_REPLACES, HALF_A_FILE):
        world.filter("", "", fails=False, on=NEW_TRIGGER if moment == WHILE_GIT_ADDS else TRIGGER)
        half = ""
        if moment == HALF_A_FILE:  # what a write of Git looks like that never came to its end
            new = blob(world, world.tip, CHANGED)
            (world.repos.root / "half.bin").write_bytes(new[: len(new) // 2])
            half = f'cp "{(world.repos.root / "half.bin").as_posix()}" "{CHANGED}"\n'
        body = f"if [ -e my_notes.txt ]; then\n{half}{wait}fi\ncat\n"
        (world.repos.root / "smudge.sh").write_text(body, encoding="utf-8", newline="\n")
        return ""
    if moment == BEFORE_THE_BRANCH_MOVES:
        write_hook(world.repos, world.custom, "reference-transaction",
                   f'#!/bin/sh\nif [ "$1" = prepared ] && grep -q " refs/heads/main$"; then\n{wait}fi\nexit 0\n')
        return ""
    if moment == WHILE_COMBINING:
        write_hook(world.repos, world.custom, "commit-msg", f"#!/bin/sh\n{wait}")
        return ""
    return moment


def release(world: World) -> None:
    """Nothing waits any more: the scripts of the test are gone."""
    for name in ("reference-transaction", "commit-msg"):
        git_path(world.repos, world.custom, f"hooks/{name}").unlink(missing_ok=True)
    (world.repos.root / "smudge.sh").write_text("cat\n", encoding="utf-8", newline="\n")


def cut_off(world: World, moment: str, *, tree: bool) -> None:
    """Pull and end it at that moment: the app alone (Git finishes its own step) or every process of it."""
    with app(world, hold(world, moment)) as (child, job, reached):
        wait_for(reached.exists, moment)
        if tree:
            job.end()
        else:
            child.kill()
            child.wait()
            (world.repos.root / "go").touch()  # Git goes on alone
        wait_for(lambda: job.active() == 0, "everything of the Pull ended")
    release(world)


def locks(world: World) -> list[Path]:
    folder = git_path(world.repos, world.custom, "HEAD").parent
    return [path for path in folder.rglob("*.lock") if path.is_file()]


def time_passes(world: World) -> None:
    for path in locks(world):
        then = time.time() - TEN_MINUTES
        os.utime(path, (then, then))


def pull(world: World):
    return gitsync.pull(world.repos.parent, git=gitfixtures.sync_git())


def new_files(world: World) -> dict[str, bytes | None]:
    """The files of the update as Custom should hold them afterwards: as Git itself would write them."""

    def written(rel: str) -> bytes | None:
        argv = [gitfixtures.GIT, "-C", str(world.custom), "cat-file", "--filters", f"{world.tip}:{rel}"]
        done = subprocess.run(argv, capture_output=True, timeout=60, env=world.repos.env)
        return done.stdout if done.returncode == 0 else None

    return {rel: written(rel) for rel in world.old_files}


def check_finished(world: World, outcome, *, kept: dict[str, bytes] | None = None) -> None:
    """Custom is on the new state and holds nothing that is not committed but the user's own files (and `kept`)."""
    kept = kept or {}
    assert outcome.kind in (gitsync.PULLED, gitsync.NOTHING_TO_PULL), (outcome.text, outcome.output, sorted(world.status()))
    if world.combine:
        assert world.tip in world.repos.git(world.custom, "rev-list", "--parents", "-n", "1", "HEAD").split()
    else:
        assert world.head() == world.tip
    assert world.files_of_the_update() == {**new_files(world), **kept}
    assert world.status() == OWN | set(kept)
    for rel, data in world.own.items():
        assert (world.custom / rel).read_bytes() == data
    assert locks(world) == []


def ends():
    """Each moment where a cut-off leaves another state, for an update that moves forward (with Windows line ends) and a combine."""
    for combine in (False, True):
        for moment, tree in (
            (WHILE_GIT_ADDS, False), (WHILE_GIT_ADDS, True), (BETWEEN, False), (WHILE_GIT_REPLACES, False),
            (WHILE_GIT_REPLACES, True), (HALF_A_FILE, True), (BEFORE_THE_BRANCH_MOVES, True),
        ):
            name = f"{'combine' if combine else 'forward'}-{moment}-{'tree' if tree else 'app'}"
            yield pytest.param(combine, moment, tree, id=name.replace(" ", "_"))


@pytest.mark.parametrize("combine, moment, tree", list(ends()))
def test_the_next_pull_goes_on(tmp_path, tmp_path_factory, combine, moment, tree):
    world = World(tmp_path / "world", tmp_path_factory, combine=combine, autocrlf=not combine)
    cut_off(world, moment, tree=tree)
    time_passes(world)
    check_finished(world, pull(world))


@pytest.mark.parametrize("before", ["drop_left_over", "update-index", "read-tree"])
def test_a_pull_that_puts_a_cut_off_one_right_can_be_cut_off_too(tmp_path, tmp_path_factory, before):
    world = World(tmp_path / "world", tmp_path_factory, combine=False)
    cut_off(world, HALF_A_FILE, tree=True)
    time_passes(world)
    with app(world, before) as (child, job, reached):
        wait_for(reached.exists, before)
        job.end()
        wait_for(lambda: job.active() == 0, "the second Pull ended")
    check_finished(world, pull(world))


def test_a_combine_that_was_cut_off_leaves_nothing_for_good(tmp_path, tmp_path_factory):
    """The next combine works at once; a day later it also clears the folder and the note of the old one (IN-02)."""
    world = World(tmp_path / "world", tmp_path_factory, combine=True)
    cut_off(world, WHILE_COMBINING, tree=True)
    note = next(git_path(world.repos, world.custom, "worktrees").glob("*/gitdir"))
    holder = Path(note.read_text(encoding="utf-8").strip()).parent.parent
    assert holder.name.startswith("kicad-library-manager-pull-") and holder.is_dir()
    foreign = holder.with_name(holder.name.removeprefix("kicad-library-manager-"))
    foreign.mkdir()
    try:
        for path in (holder, note, foreign):
            os.utime(path, (time.time() - 90_000,) * 2)
        check_finished(world, pull(world))
        assert not holder.exists() and not note.parent.exists() and foreign.is_dir()
    finally:
        foreign.rmdir()


# -- the user goes on before the next Pull ----------------------------------------------------------------------------------


def test_what_the_user_saves_after_the_cut_stays(tmp_path, tmp_path_factory):
    """A new file that arrived and was edited since: the update goes on around it. A library edited since: named, untouched."""
    world = World(tmp_path / "world", tmp_path_factory, combine=False)
    cut_off(world, BETWEEN, tree=False)
    world.act(ADDED, "save")
    world.act(CHANGED, "save")
    outcome = pull(world)
    assert outcome.kind == gitsync.UNCOMMITTED and outcome.files == (CHANGED,)
    assert (world.custom / CHANGED).read_bytes() == SAVED == (world.custom / ADDED).read_bytes()
    (world.custom / CHANGED).write_bytes(world.old_files[CHANGED])
    outcome = pull(world)
    check_finished(world, outcome, kept={ADDED: SAVED})
    assert ADDED in outcome.note


def commit_all(world: World, *, only: set[str] | None = None):
    """Git > Commit Changes...: everything ticked, or only the files named."""
    changes = read_pending(world.repos.parent)
    plan = pending_commit_plan(changes, [part.key for part in changes.parts], True)
    if only is not None:
        plan = dataclasses.replace(plan, files=tuple(file for file in plan.files if file.rel in only))
    return run_commit(plan, "What was there", False)


def test_a_user_who_commits_the_files_of_the_cut_off_pull_can_still_pull(tmp_path, tmp_path_factory):
    """The old answer sent the user to Commit Changes, and after that Pull refused for good (CR-01)."""
    world = World(tmp_path / "world", tmp_path_factory, combine=False)
    part = write_atomic_part(world.other.folder, "Atomic_Regulator_Linear", "NEW1")
    world.other.change({}, message="A part")
    cut_off(world, BETWEEN, tree=False)
    changes = read_pending(world.repos.parent)
    arrived = {file.rel for item in changes.parts for file in item.files} | {file.rel for file in changes.other_files}
    assert {*part[1:], ADDED} <= arrived
    assert commit_all(world, only=arrived - OWN).committed
    outcome = pull(world)
    assert outcome.kind == gitsync.PULLED, outcome.text
    assert (outcome.ahead, outcome.behind) == (2, 0) and world.status() == OWN
    assert (world.custom / part[0]).read_bytes() == (world.other.folder / part[0]).read_bytes()


def test_a_commit_never_takes_a_file_git_had_only_begun_and_clears_the_lock(tmp_path, tmp_path_factory):
    world = World(tmp_path / "world", tmp_path_factory, combine=False)
    cut_off(world, HALF_A_FILE, tree=True)
    outcome = commit_all(world)  # a moment later: nobody can know yet whether Git still works
    assert [issue.code for issue in outcome.issues] == ["commit.locked"] and locks(world)
    time_passes(world)
    outcome = commit_all(world)
    assert [issue.code for issue in outcome.issues] == ["commit.cut_off"] and world.head() == world.before
    assert CHANGED in outcome.issues[0].text and "Press Git > Pull" in outcome.issues[0].text
    assert commit_all(world, only={"my_notes.txt"}).committed and locks(world) == []
    assert (world.custom / CHANGED).read_bytes() == world.old_files[CHANGED]
    outcome = pull(world)
    assert outcome.kind == gitsync.PULLED and world.status() == {"notes/kept.txt"}
    assert world.files_of_the_update() == new_files(world)


# -- Git alone is ended, and the app lives -------------------------------------------------------------------------------------


def test_when_only_git_is_ended_the_update_is_undone_at_once(tmp_path, tmp_path_factory, monkeypatch):
    world = World(tmp_path / "world", tmp_path_factory, combine=False)
    hold(world, HALF_A_FILE)
    started = []
    real = subprocess.Popen

    def popen(argv, **options):
        child = real(argv, **options)
        if "--ff-only" in argv:
            started.append(child)
            Thread(target=lambda: (wait_for((world.repos.root / "reached").exists, "Git writes"), child.kill()), daemon=True).start()
        return child

    with monkeypatch.context() as patched:
        patched.setattr(procs.subprocess, "Popen", popen)
        outcome = pull(world)
    (world.repos.root / "go").touch()
    release(world)
    assert started and outcome.kind == gitsync.UPDATE_FAILED, outcome.text
    assert world.files_of_the_update() == world.old_files and world.status() == OWN and locks(world) == []
    check_finished(world, pull(world))


# -- a lock somebody may still own is never removed (T-22-74) --------------------------------------------------------------


@pytest.mark.parametrize("owner", ["young", "a program has it open", "an older Git runs"])
def test_a_lock_that_may_have_an_owner_stays(tmp_path, tmp_path_factory, monkeypatch, owner):
    world = World(tmp_path / "world", tmp_path_factory, combine=False)
    lock = git_path(world.repos, world.custom, "index.lock")
    ctx = GitContext(Path(gitfixtures.GIT))
    with ExitStack() as after:
        if owner == "an older Git runs":
            git = subprocess.Popen([gitfixtures.GIT, "-C", str(world.custom), "cat-file", "--batch"], stdin=subprocess.PIPE,
                                   stdout=subprocess.DEVNULL)
            after.callback(git.wait)
            after.callback(git.stdin.close)
            time.sleep(0.5)
            monkeypatch.setattr(gitops, "LEFT_OVER_AGE", 0.0)
        lock.write_bytes(b"")
        if owner == "a program has it open":
            time_passes(world)
            after.enter_context(locked_file(lock))
        outcome = pull(world)
        assert lock.exists() and outcome.kind == gitsync.UPDATE_FAILED and world.files_of_the_update() == world.old_files
        said = "Another program is using Custom right now." if owner == "young" else "An earlier Git step in Custom was cut off."
        assert outcome.text.startswith(said)
    time_passes(world)
    assert gitops.look_at_locks(ctx, world.custom).state == gitops.LEFT_OVER


# -- entries of Git's list that hold nothing of the user (WR-02) ---------------------------------------------------------------


def test_entries_without_work_of_the_user_stop_no_pull(tmp_path, tmp_path_factory):
    """A file marked for a commit and then deleted, also one the update brings, and files only taken out of Git's list."""
    world = World(tmp_path / "world", tmp_path_factory, combine=True)
    for rel in ("3DModels/wrong.step", ADDED):
        world.act(rel, "save")
        world.repos.git(world.custom, "add", "--", rel)
        world.act(rel, "delete")
    world.repos.git(world.custom, "rm", "-q", "--cached", "--", CHANGED, "3DModels/mine.step")
    listed = read_pending(world.repos.parent)
    assert {file.rel for file in listed.other_files} == OWN and not listed.parts  # Commit Changes shows none of them
    outcome = pull(world)
    assert outcome.kind == gitsync.PULLED, outcome.text
    assert world.files_of_the_update() == new_files(world)
    assert (world.custom / "3DModels/mine.step").read_bytes() == b"mine\n"


# -- line ends: the app writes Unix ones, Git for Windows checks out Windows ones (follow-up of plan 22-31) --------------------------


def unix_world(tmp_path, factory) -> World:
    """core.autocrlf is true, and the libraries are on the disk with the Unix line ends the app wrote: Git calls them unchanged."""
    world = World(tmp_path / "world", factory, combine=False)
    world.repos.git(world.custom, "config", "core.autocrlf", "true")
    for rel in (CHANGED, TRIGGER):
        (world.custom / rel).write_bytes(world.old_files[rel])
    time.sleep(1.1)  # Git notes the length of a file only when it was not written in the same moment
    world.repos.git(world.custom, "add", "--", CHANGED, TRIGGER)
    assert b"\r" not in world.old_files[CHANGED] and world.status() == OWN
    return world


def test_a_library_with_unix_line_ends_goes_back_as_it_was_and_the_next_pull_goes_on(tmp_path, tmp_path_factory):
    """Put back with Windows line ends it had another length, which Git takes for a change: every later Pull named it."""
    world = unix_world(tmp_path, tmp_path_factory)
    cut_off(world, HALF_A_FILE, tree=True)
    time_passes(world)
    check_finished(world, pull(world))


def test_the_same_when_a_commit_comes_before_the_next_pull(tmp_path, tmp_path_factory):
    world = unix_world(tmp_path, tmp_path_factory)
    cut_off(world, HALF_A_FILE, tree=True)
    time_passes(world)
    assert commit_all(world, only={"my_notes.txt"}).committed
    assert (world.custom / CHANGED).read_bytes() == world.old_files[CHANGED] and CHANGED not in world.status()
    outcome = pull(world)
    assert outcome.kind == gitsync.PULLED, outcome.text
    assert world.status() == {"notes/kept.txt"} and world.files_of_the_update() == new_files(world)


@pytest.mark.parametrize("now", ["windows", "unix", "both", "input", "eol=lf"])
def test_a_file_that_differs_only_in_its_line_ends_stops_nothing(tmp_path, tmp_path_factory, now):
    """However it came to be (another program saved it again): Git lists it, and refuses a commit of it (22-REVIEW-3 WR-01)."""
    world = unix_world(tmp_path, tmp_path_factory)
    unix = world.old_files[CHANGED]
    windows = unix.replace(b"\n", b"\r\n")
    both = unix.replace(b"\n", b"\r\n", 1)
    if now == "input":
        world.repos.git(world.custom, "config", "core.autocrlf", "input")
    if now == "eol=lf":
        git_path(world.repos, world.custom, "info").mkdir(exist_ok=True)
        git_path(world.repos, world.custom, "info/attributes").write_bytes(b"* text=auto eol=lf\n")
    if now == "unix":  # Git knows the file with Windows line ends, as after a checkout
        (world.custom / CHANGED).write_bytes(windows)
        world.repos.git(world.custom, "add", "--", CHANGED)
        time.sleep(1.1)
        world.repos.git(world.custom, "update-index", "-q", "--refresh", check=False)
    (world.custom / CHANGED).write_bytes({"unix": unix, "both": both}.get(now, windows))
    assert CHANGED in world.status()
    listed = read_pending(world.repos.parent)
    assert {file.rel for file in listed.other_files} == OWN and not listed.parts
    check_finished(world, pull(world))


@pytest.mark.parametrize("edit", ["a real change", "a real change with both", "line ends Git keeps"])
def test_other_line_ends_hide_no_work_of_the_user(tmp_path, tmp_path_factory, edit):
    world = unix_world(tmp_path, tmp_path_factory)
    saved = world.old_files[CHANGED].replace(b"\n", b"\r\n", 1 if edit.endswith("both") else -1)
    if edit != "line ends Git keeps":
        saved = saved.replace(b"kicad_symbol_lib", b"kicad_symbol_LIB", 1)  # the same length as with line ends alone
    else:
        world.repos.git(world.custom, "config", "core.autocrlf", "false")  # now they are a change for Git too
    (world.custom / CHANGED).write_bytes(saved)
    listed = read_pending(world.repos.parent)
    assert CHANGED in {file.rel for file in listed.other_files} | {file.rel for part in listed.parts for file in part.files}
    outcome = pull(world)
    assert outcome.kind == gitsync.UNCOMMITTED and outcome.files == (CHANGED,)
    assert (world.custom / CHANGED).read_bytes() == saved
