"""A Pull never changes or deletes what the user saved, at whatever moment it was saved (plan 22-28, 22-REVIEW CR-01, T-22-69).

KiCad can save a library while Git > Pull works. Each test plays one such moment against real local repositories: a file the
update changes, adds or deletes is saved (or made, or deleted) by "the user" right then, for an update that moves Custom
forward and for one that combines both sides. The judge knows one rule: the bytes the user saved are on the disk afterwards,
every other file of the user is as it was, and the files of the update are all of the one version or all of the other.
Every answer has to be true: it never says nothing was changed when Custom moved, and it names the file of the user.
"""

import shutil
import subprocess
import sys
import time
from pathlib import Path

import gitfixtures
import pytest
from gitfixtures import commit_file, git_path, make_remote_for, make_superproject, requires_git, second_clone, write_hook

from kicad_lib_manager import gitsync

pytestmark = [pytest.mark.slow, requires_git]

HOST = "example.invalid"
CHANGED = "Symbols/Atomic_Connector.kicad_sym"
ADDED = "3DModels/new_folder/added.step"
DELETED = "3DModels/gone.step"
TRIGGER = "zz_last.trigger"  # the file Git replaces last: its filter is a program that runs while Git writes
NEW_TRIGGER = "3DModels/zz_new.trigger"  # the file Git adds last, before it replaces any file
TARGETS = {"changed": CHANGED, "added": ADDED, "deleted": DELETED}
SAVED = b"(kicad_symbol_lib (saved by the user a moment ago))\n"

AFTER_THE_CHECKS = "after the checks"
WHILE_COMBINING = "while both sides are combined"
WHILE_GIT_ADDS = "while Git adds the new files"
AS_IT_STARTS = "as the update starts"
BEFORE_IT_REPLACES = "before Git replaces a file"
WHILE_GIT_WRITES = "while Git writes"
BEFORE_GIT_FAILS = "while Git writes and then fails"
IN_A_SCRIPT = "in a script after the update"
DURING_THE_UNDO = "during the undo"
MOMENTS = (
    AFTER_THE_CHECKS, WHILE_COMBINING, AS_IT_STARTS, WHILE_GIT_ADDS, BEFORE_IT_REPLACES, WHILE_GIT_WRITES, BEFORE_GIT_FAILS,
    IN_A_SCRIPT, DURING_THE_UNDO,
)
EARLY = (AFTER_THE_CHECKS, WHILE_COMBINING, AS_IT_STARTS)
ONLY_NEW_FILES_WRITTEN = (WHILE_GIT_ADDS, BEFORE_IT_REPLACES)  # the new files are there, the others are as they were


_built: dict[tuple[bool, bool], tuple[Path, str]] = {}  # the worlds this worker has built: each test works on a copy


class World:
    """Custom, a remote with news (a changed, an added and a deleted file), and the user's own work beside it."""

    def __init__(self, root: Path, factory, *, combine: bool, autocrlf: bool = False):
        self.combine = combine
        if (combine, autocrlf) not in _built:
            self._open(factory.mktemp("pull_world"), build=True, autocrlf=autocrlf)
            _built[(combine, autocrlf)] = (self.repos.root, self.tip)
        source, self.tip = _built[(combine, autocrlf)]
        shutil.copytree(source, root)
        self._open(root, source=source, autocrlf=autocrlf)
        self.before = self.head()
        # the user's own work that has nothing to do with the update: changed, untracked and ignored
        self.own = {"notes/kept.txt": b"kept, and edited\n", "my_notes.txt": b"untracked\n", "3DModels/mine.bak": b"ignored\n"}
        for rel, data in self.own.items():
            (self.custom / rel).write_bytes(data)
        self.old_files = self.files_of_the_update()

    def _open(self, root: Path, *, build: bool = False, autocrlf: bool = False, source: Path | None = None) -> None:
        if not build:
            self.repos = gitfixtures._repos(root)
            self.custom = self.repos.custom
            bare, old = (folder / "linked_remote.git" for folder in (root, source))
            self.repos.git(self.custom, "config", "--rename-section", f"url.{old.as_posix()}", f"url.{bare.as_posix()}")
            self.other = gitfixtures.SecondClone(self.repos, root / "second_clone", "main")
            self.repos.git(self.other.folder, "remote", "set-url", "origin", str(bare))
            for repo in (self.custom, self.other.folder):  # the copy still names the hooks folder of the one it was made from
                gitfixtures._local_config(self.repos, repo, autocrlf and repo == self.custom)
            return
        self.repos = make_superproject(root, autocrlf=autocrlf)
        self.custom = self.repos.custom
        bare = make_remote_for(self.repos, shared=True)
        self.other = second_clone(self.repos, bare)
        self.other.change({DELETED: "gone soon\n", "notes/kept.txt": "kept\n", TRIGGER: "first\n"}, message="Files to work on")
        self.repos.git(self.custom, "fetch", "origin")
        self.repos.git(self.custom, "merge", "--ff-only", "origin/main")
        old = self.repos.git(self.custom, "show", f"HEAD:{CHANGED}").encode("utf-8")
        self.tip = self.other.change(
            {CHANGED: old + b"\n; from the other computer\n", ADDED: "added\n", "Symbols/Atomic_Other.kicad_sym": "other\n",
             TRIGGER: "last\n", NEW_TRIGGER: "new\n"},
            delete=[DELETED], message="News",
        )
        if self.combine:
            commit_file(self.repos, self.custom, "3DModels/mine.step", b"mine\n", "Mine")

    def head(self) -> str:
        return self.repos.git(self.custom, "rev-parse", "HEAD").strip()

    def files_of_the_update(self) -> dict[str, bytes | None]:
        paths = (CHANGED, ADDED, DELETED, "Symbols/Atomic_Other.kicad_sym", TRIGGER, NEW_TRIGGER)
        return {rel: (self.custom / rel).read_bytes() if (self.custom / rel).is_file() else None for rel in paths}

    def act(self, target: str, action: str) -> None:
        """What the user's program does at that moment."""
        path = self.custom / target
        if action == "save":
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(SAVED)
        else:
            path.unlink(missing_ok=True)

    def script(self, target: str, action: str, *, end: str) -> str:
        """The same as a shell script Git starts; it acts only in Custom itself (my_notes.txt is nowhere else)."""
        saved = self.repos.root / "saved.bin"
        saved.write_bytes(SAVED)
        place = Path(target).parent.as_posix()
        do = f'mkdir -p "{place}" && cp "{saved.as_posix()}" "{target}"' if action == "save" else f'rm -f "{target}"'
        if not action:
            do = "true"
        return f"#!/bin/sh\nif [ -e my_notes.txt ]; then\n{do}\n{end}\nfi\n"

    def filter(self, target: str, action: str, *, fails: bool, on: str = TRIGGER) -> None:
        """Git runs this program while it writes the file `on`: TRIGGER comes after every other file of the update."""
        body = self.script(target, action, end="exit 1" if fails else "true") + "cat\n"
        program = self.repos.root / "smudge.sh"
        program.write_text(body, encoding="utf-8", newline="\n")
        self.repos.git(self.custom, "config", "filter.watch.smudge", f"sh '{program.as_posix()}'")
        self.repos.git(self.custom, "config", "filter.watch.required", "true")
        self.repos.git(self.custom, "config", "filter.watch.clean", "cat")
        attributes = git_path(self.repos, self.custom, "info/attributes")
        attributes.parent.mkdir(parents=True, exist_ok=True)
        attributes.write_text(f"{on} filter=watch\n", encoding="utf-8", newline="\n")

    def pull(self, before_call=None, **kwargs):
        """Run a Pull; before_call(arguments after -C <folder>, in_custom) is told before every local Git call."""

        def runner(argv, **options):
            where = argv.index("-C")
            if before_call is not None:
                before_call(list(argv[where + 2:]), Path(argv[where + 1]).resolve() == self.custom.resolve())
            return subprocess.run(argv, **options)

        git = gitsync.SyncGit(Path(gitfixtures.GIT), allow_file=True, runner=runner)
        return gitsync.pull(self.repos.parent, git=git, **kwargs)

    def status(self) -> set[str]:
        text = self.repos.git(self.custom, "status", "--porcelain=v1", "--untracked-files=all", "--no-renames", "-z")
        return {entry[3:] for entry in text.split("\0") if entry}


def play(world: World, moment: str, target: str, action: str):
    """Pull, with the user's action at exactly that moment; returns the outcome and whether the action happened."""
    done = []

    def once():
        if not done:
            done.append(1)
            world.act(target, action)

    if moment == AFTER_THE_CHECKS:
        return world.pull(on_apply=once), done
    if moment in (WHILE_COMBINING, AS_IT_STARTS, BEFORE_IT_REPLACES):
        wanted = {WHILE_COMBINING: ["--no-ff"], AS_IT_STARTS: ["-m", "--ff-only"], BEFORE_IT_REPLACES: ["--ff-only"]}[moment]

        def before_call(call, in_custom):
            if call[0] in ("merge", "read-tree") and call[1] in wanted:
                once()

        return world.pull(before_call), done
    if moment in (WHILE_GIT_ADDS, WHILE_GIT_WRITES, BEFORE_GIT_FAILS):
        world.filter(target, action, fails=moment == BEFORE_GIT_FAILS, on=NEW_TRIGGER if moment == WHILE_GIT_ADDS else TRIGGER)
        return world.pull(), [1]
    if moment == IN_A_SCRIPT:
        write_hook(world.repos, world.custom, "post-merge", world.script(target, action, end="true"))
        return world.pull(), [1]
    world.filter(target, "", fails=True)  # the update stops halfway; the user acts when the undo has begun
    merged = []

    def before_call(call, in_custom):
        if call[0] == "merge" and in_custom:
            merged.append(1)
        elif merged and (call[0] in ("reset", "checkout") or call[:2] == ["cat-file", "--filters"]):
            once()

    return world.pull(before_call), done


def check(world: World, outcome, target: str, action: str):
    """The one rule, and that the answer is true."""
    now = world.files_of_the_update()
    if action == "save":
        assert now[target] == SAVED, f"the user's save is gone: {outcome.text}"
    for rel, data in world.own.items():
        assert (world.custom / rel).read_bytes() == data, rel
    moved = world.head() != world.before
    # every other file of the update is of one version, the one the branch is on
    tip_files = {rel: blob(world, world.tip, rel) for rel in now}
    for rel, data in now.items():
        if rel != target:
            assert data == (tip_files[rel] if moved else world.old_files[rel]), (rel, outcome.text, outcome.note, world.status())
    assert world.status() - {target} == {"my_notes.txt", "notes/kept.txt"}
    if moved:
        assert outcome.kind == gitsync.PULLED
        if action == "save" or now[target] != tip_files[target]:
            assert target in outcome.note and "changed on this computer" in outcome.note
    else:
        assert not outcome.ok and outcome.kind != gitsync.UPDATE_HALFWAY
        if action == "save":
            assert target in outcome.text
    said = f"{outcome.text} {outcome.note}".lower()
    assert not (moved and "nothing was changed" in said)
    assert "undone and nothing was changed" not in said or action != "save"
    # nothing is left behind: no open step, no conflict, no extra working folder, no lock
    custom = world.custom
    assert world.repos.git(custom, "ls-files", "-u").strip() == ""
    assert len(world.repos.git(custom, "worktree", "list", "--porcelain").split("worktree ")) == 2
    for name in ("MERGE_HEAD", "index.lock"):
        assert not git_path(world.repos, custom, name).exists()


def blob(world: World, commit: str, rel: str) -> bytes | None:
    found = subprocess.run(
        [gitfixtures.GIT, "-C", str(world.other.folder), "cat-file", "blob", f"{commit}:{rel}"], capture_output=True, timeout=60
    )
    return found.stdout if found.returncode == 0 else None


def cases():
    for combine in (False, True):
        for moment in MOMENTS:
            if moment == WHILE_COMBINING and not combine:
                continue
            for kind, target in TARGETS.items():
                for action in ("save", "delete"):
                    early = moment in EARLY or (moment in ONLY_NEW_FILES_WRITTEN and kind != "added")
                    if action == "delete" and (kind == "added" if early else kind == "deleted"):
                        continue  # there is no file the user could delete at that moment
                    name = f"{'combine' if combine else 'forward'}-{moment}-{kind}-{action}"
                    yield pytest.param(combine, moment, target, action, id=name.replace(" ", "_"))


@pytest.mark.parametrize(("combine", "moment", "target", "action"), list(cases()))
def test_what_the_user_saves_survives_at_every_moment(tmp_path, tmp_path_factory, combine, moment, target, action):
    world = World(tmp_path / "world", tmp_path_factory, combine=combine)
    outcome, acted = play(world, moment, target, action)
    assert acted, "the moment never came"
    check(world, outcome, target, action)
    if (moment in EARLY or (moment in ONLY_NEW_FILES_WRITTEN and target != ADDED)) and action == "save":
        # Git was never let near the file, or refused by itself: nothing to undo, and the sentence says what to do
        assert outcome.kind == gitsync.UNCOMMITTED and outcome.files == (target,)
        assert outcome.text == (
            "Nothing was changed. These files have changes that are not committed, and the update would overwrite them: "
            f"{target}. Commit them first (Git > Commit Changes...), then pull."
        )
        assert world.files_of_the_update() == {**world.old_files, target: SAVED}
    if moment in (WHILE_GIT_WRITES, IN_A_SCRIPT) or (moment in ONLY_NEW_FILES_WRITTEN and target == ADDED):
        assert outcome.kind == gitsync.PULLED and target in world.status()  # the finished update stays, the save is on top


# -- the same cause at other places ---------------------------------------------------------------------------------------


@pytest.fixture
def forward(tmp_path, tmp_path_factory):
    return World(tmp_path / "world", tmp_path_factory, combine=False)


@pytest.fixture
def combine(tmp_path, tmp_path_factory):
    return World(tmp_path / "world", tmp_path_factory, combine=True)


def test_a_combine_that_fails_never_takes_back_a_file_that_has_nothing_to_do_with_it(combine):
    """Git's own combine takes every tracked file back when it fails: a save of another file made meanwhile went with it."""
    world = combine
    other = "notes/kept.txt"  # no file of the update, and it holds an edit of the user already
    world.filter(other, "save", fails=False, on=NEW_TRIGGER)  # a new file: taking it back runs no program a second time
    # another program looks at a file the update replaces, so Git cannot replace it and the update fails
    with open(world.custom / CHANGED, "rb"):
        outcome = world.pull()
    assert not outcome.ok
    assert (world.custom / other).read_bytes() in (SAVED, world.own[other])
    if outcome.kind == gitsync.UPDATE_FAILED:
        assert world.files_of_the_update() == world.old_files
    saved = (world.custom / other).read_bytes()
    world.own[other] = saved
    # the moment came: the filter program ran in Custom while Git wrote there
    assert saved == SAVED


@pytest.mark.parametrize("kind", ["forward", "combine"])
def test_a_file_the_ignore_rules_hide_is_not_overwritten_when_it_appears_at_the_last_moment(tmp_path, tmp_path_factory, kind):
    world = World(tmp_path / "world", tmp_path_factory, combine=kind == "combine")
    hidden = "3DModels/model.bak"  # ignored here, but another computer committed one
    world.other.write(hidden, "theirs\n")
    world.repos.git(world.other.folder, "add", "-f", "--", hidden)
    world.other.commit("A backup file")
    world.other.push()

    def before_call(call, in_custom):
        if call[0] == "merge" and in_custom:
            (world.custom / hidden).write_bytes(SAVED)

    outcome = world.pull(before_call)
    assert (world.custom / hidden).read_bytes() == SAVED
    assert outcome.kind == gitsync.UNCOMMITTED and outcome.files == (hidden,)
    assert world.head() == world.before and world.files_of_the_update() == world.old_files


def test_a_save_of_another_file_during_a_failed_update_is_not_called_damage(forward):
    world = forward
    world.filter("", "", fails=True)

    def before_call(call, in_custom):
        if call[0] == "merge" and in_custom:
            (world.custom / "my_notes.txt").write_bytes(b"edited meanwhile\n")

    outcome = world.pull(before_call)
    assert outcome.kind == gitsync.UPDATE_FAILED and "was undone and nothing was changed" in outcome.text
    assert (world.custom / "my_notes.txt").read_bytes() == b"edited meanwhile\n"
    assert world.files_of_the_update() == world.old_files and world.head() == world.before


@pytest.mark.parametrize("read", [2, 3])
@pytest.mark.parametrize("target", list(TARGETS.values()), ids=list(TARGETS))
def test_a_save_right_before_any_read_of_the_undo_is_seen(forward, monkeypatch, target, read):
    """The undo reads each file to decide (read 2) and again directly before it writes (read 3): a save before either is kept."""
    from kicad_lib_manager import pullfiles

    world, reads = forward, []
    world.filter("", "", fails=True)
    real = pullfiles.UpdateFiles._read

    def reading(self, item):
        if item.path == target:
            reads.append(1)
            if len(reads) == read:
                world.act(target, "save")
        return real(self, item)

    monkeypatch.setattr(pullfiles.UpdateFiles, "_read", reading)
    outcome = world.pull()
    assert len(reads) >= read
    check(world, outcome, target, "save")
    assert outcome.kind == gitsync.UPDATE_FAILED and outcome.files == (target,)
    assert outcome.text == (
        f"Git could not finish the update, so it was undone. {target} changed on this computer while the update ran, so your "
        "version stays. Commit it first (Git > Commit Changes...), then pull."
    )


@pytest.mark.parametrize("target", [CHANGED, DELETED], ids=["changed", "deleted"])
def test_a_save_while_the_undo_waits_for_a_held_file_is_not_overwritten(forward, monkeypatch, target):
    """The program that holds the file is the one that saves it: after the wait the file is read again."""
    from kicad_lib_manager import fsutil

    world, tries = forward, []
    world.filter("", "", fails=True)
    real = fsutil.os.replace

    def replace(source, destination):
        if Path(destination).name == Path(target).name and not tries:
            tries.append(1)
            world.act(target, "save")  # the save ends while the first try is refused
            raise PermissionError(13, "in use")
        return real(source, destination)

    monkeypatch.setattr(fsutil.os, "replace", replace)
    outcome = world.pull()
    assert tries
    check(world, outcome, target, "save")


@pytest.mark.parametrize("combine", [False, True], ids=["forward", "combine"])
def test_with_windows_line_ends_the_undo_still_tells_the_versions_apart(tmp_path, tmp_path_factory, combine):
    world = World(tmp_path / "world", tmp_path_factory, combine=combine, autocrlf=True)
    assert b"\r\n" in world.old_files[DELETED]  # Git checked the files out with Windows line ends
    world.filter("", "", fails=True)
    outcome = world.pull()
    assert outcome.kind == gitsync.UPDATE_FAILED and "was undone and nothing was changed" in outcome.text
    assert world.files_of_the_update() == world.old_files
    assert world.status() == {"my_notes.txt", "notes/kept.txt"}
    world.repos.git(world.custom, "config", "filter.watch.smudge", "cat")
    again = world.pull()
    assert again.kind == gitsync.PULLED and again.note == ""


def test_a_file_goes_back_with_the_line_ends_it_had(tmp_path, tmp_path_factory):
    """The app writes libraries with Unix line ends also where Git checks files out with Windows ones: the undo gives that back."""
    world = World(tmp_path / "world", tmp_path_factory, combine=False, autocrlf=True)
    assert world.old_files[DELETED].endswith(b"\r\n")
    unix = world.old_files[DELETED].replace(b"\r\n", b"\n")
    (world.custom / DELETED).write_bytes(unix)
    world.repos.git(world.custom, "add", "--", DELETED)  # the same for Git: nothing to commit
    world.old_files[DELETED] = unix
    assert world.status() == {"my_notes.txt", "notes/kept.txt"}
    world.filter("", "", fails=True)
    outcome = world.pull()
    assert outcome.kind == gitsync.UPDATE_FAILED and world.files_of_the_update() == world.old_files
    assert world.status() == {"my_notes.txt", "notes/kept.txt"}


def test_with_windows_line_ends_a_save_is_kept_too(tmp_path, tmp_path_factory):
    world = World(tmp_path / "world", tmp_path_factory, combine=False, autocrlf=True)
    world.filter(CHANGED, "save", fails=True)
    outcome = world.pull()
    assert (world.custom / CHANGED).read_bytes() == SAVED and outcome.files == (CHANGED,)
    assert {rel: data for rel, data in world.files_of_the_update().items() if rel != CHANGED} == {
        rel: data for rel, data in world.old_files.items() if rel != CHANGED
    }


def test_a_save_that_is_only_the_beginning_of_the_new_version_is_the_users_too(forward, monkeypatch):
    """The beginning of the new version counts as Git's own unfinished write only when Git was ended or could not write."""
    world = forward
    beginning = blob(world, world.tip, CHANGED)[:40]
    monkeypatch.setattr(sys.modules[__name__], "SAVED", beginning)
    world.filter(CHANGED, "save", fails=True)
    outcome = world.pull()
    assert (world.custom / CHANGED).read_bytes() == beginning
    assert outcome.kind == gitsync.UPDATE_FAILED and outcome.files == (CHANGED,)


def test_the_users_save_of_a_file_whose_folder_the_update_made_keeps_the_folder(forward):
    world = forward
    world.filter(ADDED, "save", fails=True)
    outcome = world.pull()
    assert (world.custom / ADDED).read_bytes() == SAVED
    assert outcome.kind == gitsync.UPDATE_FAILED and outcome.files == (ADDED,)
    check(world, outcome, ADDED, "save")


def test_a_commit_made_by_another_program_right_after_the_update_stays_and_so_does_the_update(forward):
    world = forward
    made = []

    def before_call(call, in_custom):
        # the first question after the update: another program has just committed on top of it
        if made == ["merge"] and in_custom:
            made.append("commit")
            world.repos.git(world.custom, "commit", "--allow-empty", "-m", "Made by another program")
        if call[0] == "merge" and in_custom:
            made.append("merge")

    outcome = world.pull(before_call)
    assert made == ["merge", "commit"]
    assert outcome.kind == gitsync.PULLED and (outcome.ahead, outcome.behind) == (1, 0) and outcome.tip == world.tip
    assert world.repos.git(world.custom, "log", "-1", "--format=%s").strip() == "Made by another program"
    assert world.status() == {"my_notes.txt", "notes/kept.txt"}


@pytest.mark.parametrize("way", ["branch", "commit"])
def test_when_another_program_moves_custom_before_the_update_nothing_is_written(forward, way):
    world = forward

    def move():
        if way == "branch":
            world.repos.git(world.custom, "switch", "-c", "elsewhere")
        else:
            world.repos.git(world.custom, "commit", "--allow-empty", "-m", "Made by another program")

    outcome = world.pull(on_apply=move)
    assert outcome.kind == gitsync.UPDATE_FAILED
    assert outcome.text == "Another program is using Custom right now. Nothing was changed. Close it (or wait a few minutes), then try again."
    assert world.files_of_the_update() == world.old_files


def test_when_another_program_moves_custom_while_the_update_stops_no_file_is_touched(forward):
    world = forward
    world.filter(CHANGED, "save", fails=True)
    moved = []

    def before_call(call, in_custom):
        if moved == ["merge"]:
            moved.append("switch")
            world.repos.git(world.custom, "switch", "-c", "elsewhere")
        if call[0] == "merge" and in_custom:
            moved.append("merge")

    outcome = world.pull(before_call)
    assert outcome.kind == gitsync.UPDATE_HALFWAY and "left all files as they are" in outcome.text
    assert "nothing was changed" not in outcome.text.lower()
    assert (world.custom / CHANGED).read_bytes() == SAVED
    assert (world.custom / ADDED).read_bytes() == b"added\n"  # also what the update wrote: this is another program's turn


# -- the time limit (WR-07) -------------------------------------------------------------------------------------------------


def pull_with_a_limit(world, monkeypatch, seconds):
    monkeypatch.setattr(gitsync, "APPLY_TIMEOUT", seconds)
    began = time.monotonic()
    outcome = gitsync.pull(world.repos.parent, git=gitfixtures.sync_git())  # the app's own runner: no stand-in
    return outcome, time.monotonic() - began


def test_a_script_that_never_ends_is_ended_with_everything_it_started_and_the_update_stays(forward, monkeypatch):
    world = forward
    write_hook(world.repos, world.custom, "post-merge", "#!/bin/sh\nsleep 40\necho late > late.txt\n")
    outcome, took = pull_with_a_limit(world, monkeypatch, 4)
    assert took < 20
    assert outcome.kind == gitsync.PULLED and outcome.note == (
        "The update is complete, but Git did not end normally afterwards. Press Show to see what it said."
    )
    assert world.head() == world.tip and not (world.custom / "late.txt").exists()


@pytest.mark.parametrize("hook", ["commit-msg", "pre-merge-commit"])
def test_a_script_that_never_ends_before_the_combining_commit_leaves_custom_untouched(combine, monkeypatch, hook):
    world = combine
    write_hook(world.repos, world.custom, hook, "#!/bin/sh\nsleep 40\n")
    outcome, took = pull_with_a_limit(world, monkeypatch, 4)
    assert took < 20
    assert outcome.kind == gitsync.UPDATE_FAILED and "Nothing was changed." in outcome.text
    assert world.head() == world.before and world.files_of_the_update() == world.old_files
    assert len(world.repos.git(world.custom, "worktree", "list").splitlines()) == 1


def test_an_update_ended_in_the_middle_is_undone_and_leaves_no_lock(forward, monkeypatch):
    """The limit passes while Git writes: the files it wrote go back, also one it had only begun, and Custom is not blocked."""
    world = forward
    world.filter("", "", fails=False)
    program = world.repos.root / "smudge.sh"
    new = blob(world, world.tip, CHANGED)
    half = world.repos.root / "half.bin"
    half.write_bytes(new[: len(new) // 2])  # what an unfinished write of Git looks like
    once = world.repos.root / "once"
    program.write_text(
        f'#!/bin/sh\nif [ ! -e "{once.as_posix()}" ]; then touch "{once.as_posix()}"; cp "{half.as_posix()}" "{CHANGED}"; sleep 40; fi\ncat\n',
        encoding="utf-8", newline="\n",
    )
    outcome, took = pull_with_a_limit(world, monkeypatch, 4)
    assert took < 20
    assert outcome.kind == gitsync.UPDATE_FAILED and "was undone and nothing was changed" in outcome.text
    assert world.files_of_the_update() == world.old_files and world.head() == world.before
    assert world.status() == {"my_notes.txt", "notes/kept.txt"}
    assert not git_path(world.repos, world.custom, "index.lock").exists()
    world.repos.git(world.custom, "config", "filter.watch.smudge", "cat")
    assert world.pull().kind == gitsync.PULLED  # nothing blocks the next one


def test_cancel_works_while_the_combining_commit_is_made(combine):
    world = combine
    marker = world.repos.root / "started"
    write_hook(world.repos, world.custom, "commit-msg", f'#!/bin/sh\ntouch "{marker.as_posix()}"\nsleep 40\n')
    began = time.monotonic()
    outcome = gitsync.pull(world.repos.parent, git=gitfixtures.sync_git(), stop=marker.exists)
    assert time.monotonic() - began < 25
    assert outcome.kind == gitsync.CANCELLED and outcome.text == "Cancelled. Nothing was changed."
    assert world.head() == world.before and world.files_of_the_update() == world.old_files
    assert len(world.repos.git(world.custom, "worktree", "list").splitlines()) == 1
