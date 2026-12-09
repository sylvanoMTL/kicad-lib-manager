"""Undo This Commit with real Git (plan 22-31, D-17): the files of a commit get their earlier version again, as a new commit.

The parts are made, replaced and deleted with the app's own functions and committed with its own commit step. The judge after
an undo: Custom holds what it held before the undone commit, byte for byte, the history only grew by one commit, and nothing is
left to commit. After a refusal: HEAD, Git's list of files and every file are as they were.
"""

import shutil
import subprocess
import time
from pathlib import Path

import gitfixtures
import pytest
from customfixtures import ATOMIC_FOOTPRINTS, atomic_lib, atomic_part
from gitfixtures import (
    AMPLIFIER_LIBRARY, GIT, REGULATOR_LIBRARY, commit_file, locked_file, make_new_collection, make_remote_for, requires_git,
    second_clone, write_atomic_part, write_hook,
)
from installfixtures import ATOMIC_PROPS, vendor_footprint, vendor_symbol_lib
from test_pull_user_files import ADDED, CHANGED, DELETED, SAVED, World
from zipfixtures import STEP_BYTES, make_zip

from kicad_lib_manager import gitops, gitsync, gittexts, gitundo
from kicad_lib_manager.collection import check_folder
from kicad_lib_manager.gitops import GitContext
from kicad_lib_manager.importer import commit_step
from kicad_lib_manager.importer.applier import apply_plan
from kicad_lib_manager.importer.commit_plan import build_commit_plan, default_message
from kicad_lib_manager.importer.delete_part import apply_delete, delete_commit_plan, plan_delete
from kicad_lib_manager.importer.detect import detect_candidate
from kicad_lib_manager.importer.layout import RepoLayout
from kicad_lib_manager.importer.package import open_package
from kicad_lib_manager.importer.pending import pending_commit_plan, read_pending
from kicad_lib_manager.importer.plan import InstallOptions, ToolContext
from kicad_lib_manager.importer.planner import build_plan
from kicad_lib_manager.importer.replace import build_replace_plan
from kicad_lib_manager.library_scanner import scan_all
from kicad_lib_manager.models import Issue, Severity

pytestmark = [pytest.mark.slow, requires_git]

REPO_ROOT = Path(__file__).resolve().parent.parent
AMPLIFIER = f"Symbols/{AMPLIFIER_LIBRARY}.kicad_sym"
REGULATOR = f"Symbols/{REGULATOR_LIBRARY}.kicad_sym"
PRETTY = f"Footprints/{ATOMIC_FOOTPRINTS}.pretty"
LM324N = (AMPLIFIER, f"{PRETTY}/LM324N.kicad_mod", "3DModels/LM324N.step")

_built: dict[bool, Path] = {}  # the collection this worker has built, for each kind of line ends: each test works on a copy


class Scene:
    """A collection without a remote: the starter files, then LM358N_NOPB, LM324N and the regulator, each in a commit."""

    def __init__(self, folder: Path, factory, *, autocrlf: bool = False):
        if autocrlf not in _built:
            made, _root = make_new_collection(factory.mktemp("undo_scene") / "scene", autocrlf=autocrlf)
            _built[autocrlf] = made.root
            self._open(made.root, autocrlf)
            changes = read_pending(self.root)
            for key in [part.key for part in changes.parts]:
                self.commit(pending_commit_plan(changes, [key], False))
            self.commit(pending_commit_plan(read_pending(self.root), [], True))
        shutil.copytree(_built[autocrlf], folder)
        self._open(folder, autocrlf)
        self.backups = folder / "backups"

    def _open(self, folder: Path, autocrlf: bool) -> None:
        env = gitfixtures._repos(folder).env
        root = folder / "Libs"
        none = folder / "none.git"
        self.repos = gitfixtures.GitRepos(folder, root, root / "Custom", none, none, env)
        self.root, self.custom = root, root / "Custom"
        gitfixtures._local_config(self.repos, self.custom, autocrlf)
        self.ctx = GitContext(Path(GIT))

    def git(self, *args: str) -> str:
        return self.repos.git(self.custom, *args)

    def head(self) -> str:
        return self.git("rev-parse", "HEAD").strip()

    def commit(self, cplan, message: str | None = None) -> str:
        outcome = commit_step.run_commit(cplan, message or cplan.message or default_message(cplan), False, git=self.ctx)
        assert outcome.committed and not outcome.failed, outcome.issues
        return self.head()

    def commit_all(self, message: str | None = None) -> str:
        changes = read_pending(self.root)
        return self.commit(pending_commit_plan(changes, [part.key for part in changes.parts], True), message)

    def delete(self, part: str, rel: str = AMPLIFIER) -> str:
        plan = plan_delete(RepoLayout.for_repo(self.root), rel, part, git=self.ctx)
        assert not isinstance(plan, Issue), plan
        result = apply_delete(plan, backup_root=self.backups)
        assert result.ok, result.issues
        return self.commit(delete_commit_plan(result))

    def replace_lm324n(self) -> str:
        members = [
            ("LM324N.kicad_sym", vendor_symbol_lib("LM324N", version=20251024, units=2, props=ATOMIC_PROPS)),
            ("SOIC-14.kicad_mod", vendor_footprint("SOIC-14", pads=("1", "2", "3", "4"))),
            ("LM324N.step", STEP_BYTES.replace(b"test", b"corrected")),
        ]
        with open_package(make_zip(self.repos.root / "LM324N.zip", members), REPO_ROOT) as package:
            candidate, _ = detect_candidate(package)
            options = InstallOptions(library=AMPLIFIER_LIBRARY)
            rp = build_replace_plan(candidate, options, RepoLayout.for_repo(self.root), ToolContext(), git=self.ctx)
            assert not rp.plan.blocked, rp.plan.issues
            result = apply_plan(rp.plan, backup_root=self.backups)
            assert result.ok, result.issues
            return self.commit(build_commit_plan(result, rp.plan, vendor_label="Ultra Librarian"))

    def import_part(self, part: str, library: str) -> bool:
        """Import a package of the part into the library, which need not exist."""
        members = [
            (f"{part}.kicad_sym", vendor_symbol_lib(part, version=20251024, units=2, props=ATOMIC_PROPS)),
            ("SOIC-14.kicad_mod", vendor_footprint("SOIC-14", pads=("1", "2", "3", "4"))),
            (f"{part}.step", STEP_BYTES),
        ]
        with open_package(make_zip(self.repos.root / f"{part}.zip", members), REPO_ROOT) as package:
            candidate, _ = detect_candidate(package)
            plan = build_plan(candidate, InstallOptions(library=library), RepoLayout.for_repo(self.root), ToolContext())
            result = apply_plan(plan, backup_root=self.backups)
            assert result.ok, (plan.issues, result.issues)
            return result.ok

    def files(self) -> dict[str, bytes]:
        """Every file of Custom but Git's own folder."""
        return {
            path.relative_to(self.custom).as_posix(): path.read_bytes()
            for path in self.custom.rglob("*") if path.is_file() and ".git" not in path.relative_to(self.custom).parts
        }

    def state(self):
        """What a refusal must leave as it was: the branch, Git's list, the files, and no folder or note of ours."""
        listed = self.git("ls-files", "-s", "-z"), self.git("status", "--porcelain=v1", "-z", "--untracked-files=all")
        return self.head(), self.git("worktree", "list"), listed, self.files(), self.notes()

    def notes(self) -> list[str]:
        folder = gitfixtures.git_path(self.repos, self.custom, "HEAD").parent
        return sorted(path.name for path in folder.iterdir() if path.name.startswith("kicad-library-manager") or path.suffix == ".lock")

    def plan(self, commit: str):
        return gitundo.plan_undo(self.root, commit)

    def undo(self, commit: str):
        """Plan and undo; the history grew by exactly one commit on top, and nothing is left to commit or lying around."""
        before, log = self.head(), self.git("rev-list", "HEAD").split()
        plan = self.plan(commit)
        assert isinstance(plan, gitundo.UndoPlan), plan.text
        assert self.head() == before  # the plan writes nothing
        outcome = gitundo.undo_commit(self.root, commit)
        assert outcome.kind == gitsync.UNDONE, (outcome.text, outcome.output)
        assert self.git("rev-list", "HEAD").split() == [self.head(), *log]
        assert self.git("rev-list", "--parents", "-n", "1", "HEAD").split() == [self.head(), before]
        assert self.git("status", "--porcelain").strip() == "" and self.notes() == []
        assert len(self.git("worktree", "list").splitlines()) == 1
        return plan, outcome


@pytest.fixture
def scene(tmp_path, tmp_path_factory):
    return Scene(tmp_path / "scene", tmp_path_factory)


def effects(plan) -> list[tuple[str, str]]:
    return [(effect.what, effect.where) for effect in plan.effects]


# -- what the owner does: delete, commit, undo -------------------------------------------------------------------------------


def test_a_deleted_and_committed_part_comes_back_and_the_undo_can_be_undone(scene):
    there = scene.files()
    deleted = scene.delete("LM324N")
    gone = scene.files()
    assert not set(LM324N[1:]) & set(gone)

    plan, outcome = scene.undo(deleted)

    assert scene.files() == there
    assert effects(plan) == [("LM324N comes back", AMPLIFIER_LIBRARY)] and plan.removed_parts == ()
    assert outcome.text == (
        f"Undone: Remove LM324N from {AMPLIFIER_LIBRARY}. LM324N is back in {AMPLIFIER_LIBRARY}."
    ) and outcome.note == ""
    short = scene.git("rev-parse", "--short", deleted).strip()
    assert scene.git("log", "-1", "--format=%B").strip() == (
        f'Undo "Remove LM324N from {AMPLIFIER_LIBRARY}"\n\nUndoes commit {short}.'
    )

    first_undo = scene.head()
    plan, outcome = scene.undo(first_undo)
    assert scene.files() == gone and plan.removed_parts == ("LM324N",)
    assert scene.git("log", "-1", "--format=%s").strip() == f'Redo "Remove LM324N from {AMPLIFIER_LIBRARY}"'
    scene.undo(scene.head())
    assert scene.files() == there
    assert scene.git("log", "-1", "--format=%s").strip() == f'Undo "Remove LM324N from {AMPLIFIER_LIBRARY}"'


def test_with_windows_line_ends_the_part_comes_back_too(tmp_path, tmp_path_factory):
    """Git writes the files it brings back with Windows line ends then, as it does at every checkout of them."""
    scene = Scene(tmp_path / "scene", tmp_path_factory, autocrlf=True)
    there = scene.files()
    scene.undo(scene.delete("LM324N"))
    now = scene.files()
    assert now.keys() == there.keys()
    assert all(now[rel].replace(b"\r\n", b"\n") == there[rel].replace(b"\r\n", b"\n") for rel in there)


@pytest.mark.parametrize("autocrlf", ["true", "input"])
def test_a_library_that_only_has_other_line_ends_stops_no_undo_and_a_real_edit_does(scene, autocrlf):
    scene.git("config", "core.autocrlf", autocrlf)
    deleted = scene.delete("LM324N")
    time.sleep(1.1)  # Git notes the length of a file only when it was not written in the same moment
    scene.repos.git(scene.custom, "update-index", "-q", "--refresh", check=False)
    both = (scene.custom / AMPLIFIER).read_bytes().replace(b"\n", b"\r\n", 3)
    edited = both.replace(b"LM358", b"LM359", 1)
    (scene.custom / AMPLIFIER).write_bytes(edited)
    assert AMPLIFIER in refused(scene, deleted, gitsync.UNCOMMITTED)
    (scene.custom / AMPLIFIER).write_bytes(both)
    assert read_pending(scene.root).parts == () and AMPLIFIER in scene.git("status", "--porcelain")
    plan, _ = scene.undo(deleted)
    assert effects(plan) == [("LM324N comes back", AMPLIFIER_LIBRARY)]


def test_a_replace_and_an_import_are_undone(scene):
    there = scene.files()
    replaced = scene.replace_lm324n()
    plan, outcome = scene.undo(replaced)
    assert scene.files() == there
    assert effects(plan) == [("LM324N goes back to its earlier version", AMPLIFIER_LIBRARY)]
    assert outcome.text.endswith("LM324N went back to its earlier version.")
    # the import of that part is older, and the last commit holds its files as it left them: it can be undone now
    imported = scene.git("log", "--format=%H", "--diff-filter=A", "--", LM324N[1]).split()[-1]
    plan, outcome = scene.undo(imported)
    assert plan.removed_parts == ("LM324N",)
    assert outcome.text.endswith(f"LM324N was removed from {AMPLIFIER_LIBRARY}.")
    left = scene.files()
    assert set(there) - set(left) == set(LM324N[1:])
    assert left[AMPLIFIER] == atomic_lib((atomic_part("LM358N_NOPB", replace={"Footprint": f"{ATOMIC_FOOTPRINTS}:LM358N_NOPB"}),))


def test_the_first_part_of_a_library_and_the_last_one(scene):
    """The library file goes with its first part and comes back with its last one."""
    there = scene.files()
    plan, _ = scene.undo(scene.git("log", "--format=%H", "--", REGULATOR).split()[0])
    assert REGULATOR not in scene.files() and plan.removed_parts == ("MCP1703T-1202E_CB",)
    scene.undo(scene.head())
    assert scene.files() == there
    plan, _ = scene.undo(scene.delete("MCP1703T-1202E_CB", REGULATOR))
    assert scene.files() == there and effects(plan) == [("MCP1703T-1202E_CB comes back", REGULATOR_LIBRARY)]


def test_files_of_no_part_and_a_message_with_odd_characters(scene):
    """A subject in quotes, a name with accents and a folder that comes with its file."""
    added = commit_file(scene.repos, scene.custom, "notes/Größe 1.txt", b"one\n", 'Say "hi" -- <b>ä</b>')
    commit_file(scene.repos, scene.custom, "other.txt", b"later, and no file of it\n", "Later")
    plan, outcome = scene.undo(added)
    assert not (scene.custom / "notes").exists() and (scene.custom / "other.txt").exists()
    assert effects(plan) == [("Größe 1.txt is removed", "Custom/notes/Größe 1.txt")]
    assert outcome.text == 'Undone: Say "hi" -- <b>ä</b>. 1 file changed.'
    assert scene.git("log", "-1", "--format=%s").strip() == 'Undo "Say "hi" -- <b>ä</b>"'


def test_a_push_sends_the_undo_as_a_plain_new_commit(scene):
    """The remote already holds the deletion: the undo goes on top of it, nothing is forced."""
    deleted = scene.delete("LM324N")
    bare = make_remote_for(scene.repos, shared=True)
    scene.git("fetch", "origin")
    scene.undo(deleted)
    outcome = gitsync.push(scene.root, git=gitfixtures.sync_git())
    assert outcome.kind == gitsync.PUSHED and outcome.text.startswith("Pushed 1 commit to ")
    assert scene.repos.git(bare, "rev-parse", "main").strip() == scene.head()


# -- what cannot be undone: nothing changes, and the sentence says what to do ----------------------------------------------------


def refused(scene: Scene, commit: str, kind: str) -> str:
    """Both the question and the undo itself refuse, in the same words, and leave everything as it was."""
    before = scene.state()
    planned, done = scene.plan(commit), gitundo.undo_commit(scene.root, commit)
    assert scene.state() == before
    assert isinstance(planned, gitsync.SyncOutcome) and (planned.kind, planned.text) == (kind, done.text), planned
    assert not done.ok
    return done.text


def test_a_commit_whose_files_changed_again_needs_the_newer_ones_undone_first(scene):
    there = scene.files()
    deleted = scene.delete("LM324N")
    write_atomic_part(scene.custom, AMPLIFIER_LIBRARY, "OPA2134", others=("LM358N_NOPB",))
    added = scene.commit_all()
    assert refused(scene, deleted, gitundo.CHANGED_LATER) == (
        f"Nothing was changed. {AMPLIFIER} changed again in later commits, so this commit cannot be undone by itself. "
        "To get a deleted part back, import it again (File > Import Part...). "
        "To take an imported part out, delete it (Libraries > Delete Part...). "
        "You can also undo those commits first, the newest one first, but what they added goes away too."
    )
    scene.undo(added)  # what the sentence says works, and it says that OPA2134 goes
    scene.undo(deleted)
    assert scene.files() == there


def test_a_commit_that_is_already_undone_is_not_sent_round_in_circles(scene):
    """22-REVIEW-3 WR-02: the only later commit is the undo, and undoing that one would bring the mistake back."""
    deleted = scene.delete("LM324N")
    scene.undo(deleted)
    assert refused(scene, deleted, gitundo.ALREADY_UNDONE) == "Nothing to undo: the files already have their earlier version."
    assert scene.plan(deleted).level is Severity.INFO
    write_atomic_part(scene.custom, AMPLIFIER_LIBRARY, "OPA2134", others=("LM358N_NOPB", "LM324N"))
    scene.commit_all()
    refused(scene, deleted, gitundo.CHANGED_LATER)  # one of its files has another content by now


def test_a_part_that_only_shares_a_footprint_or_model_is_named(scene):
    """22-REVIEW-3 WR-04: the commit does not hold OTHER, but OTHER gets the earlier footprint and 3D model with it."""
    for rel in LM324N[1:]:
        (scene.custom / rel).write_bytes((scene.custom / rel).read_bytes() + b"\n")
    corrected = scene.commit_all("Correct LM324N")
    user = atomic_lib((atomic_part("OTHER", replace={"Footprint": f"{ATOMIC_FOOTPRINTS}:LM324N"}),))
    (scene.custom / REGULATOR).write_bytes(user)
    scene.commit_all()
    footprint, model = f"Custom/{LM324N[1]}", f"Custom/{LM324N[2]}"
    (scene.custom / "Symbols/Atomic_Damaged.kicad_sym").write_bytes(b"(kicad_symbol_lib (damaged")
    assert effects(scene.plan(corrected)) == [
        ("LM324N gets the earlier 3D model", model),
        ("OTHER gets the earlier 3D model", model),
        ("LM324N gets the earlier footprint", footprint),
        ("OTHER gets the earlier footprint", footprint),
        ("Atomic_Damaged could not be read: a part in it may get the earlier 3D model", model),
        ("Atomic_Damaged could not be read: a part in it may get the earlier footprint", footprint),
        ("LM324N.step goes back to its earlier version", model),
        ("LM324N.kicad_mod goes back to its earlier version", footprint),
    ]
    (scene.custom / "Symbols/Atomic_Damaged.kicad_sym").unlink()
    _plan, outcome = scene.undo(corrected)
    assert outcome.text == (
        "Undone: Correct LM324N. 2 files changed. LM324N, OTHER got the earlier footprint. LM324N, OTHER got the earlier 3D model."
    )


def test_a_custom_without_parts_after_an_undo_is_still_opened_and_takes_parts(scene):
    """22-REVIEW-3 WR-07: Git removes the folders that become empty, in a Custom made without the app's starter files."""
    (scene.custom / ".git").rename(scene.repos.root / "other.git")
    files = scene.files()
    for path in list(scene.custom.iterdir()):
        shutil.rmtree(path) if path.is_dir() else path.unlink()
    scene.git("init", "-q", "-b", "main")
    gitfixtures._local_config(scene.repos, scene.custom, False)
    commit_file(scene.repos, scene.custom, "README.md", b"mine\n", "First")
    for rel in (AMPLIFIER, *LM324N[1:]):
        (scene.custom / rel).parent.mkdir(parents=True, exist_ok=True)
        (scene.custom / rel).write_bytes(files[rel])
    scene.git("add", "-A")
    scene.git("commit", "-q", "-m", "The first parts")
    scene.undo(scene.head())
    assert set(scene.files()) == {"README.md"}
    assert check_folder(scene.root).usable
    assert scan_all(scene.root).symbol_libs == []
    assert scene.import_part("LM324N", AMPLIFIER_LIBRARY)
    assert (scene.custom / AMPLIFIER).is_file()


def test_the_first_commit_a_combining_commit_and_one_of_another_branch(scene):
    first = scene.git("rev-list", "--max-parents=0", "HEAD").strip()
    assert refused(scene, first, gitundo.NO_EARLIER_VERSION) == gittexts.UNDO_FIRST_COMMIT
    scene.git("switch", "-q", "-c", "side")
    aside = commit_file(scene.repos, scene.custom, "side.txt", b"side\n", "Side")
    scene.git("switch", "-q", "main")
    assert refused(scene, aside, gitundo.NOT_IN_HISTORY) == gittexts.UNDO_NOT_IN_HISTORY
    assert refused(scene, "HEAD", gitundo.NOT_IN_HISTORY)  # only a full id is looked up
    commit_file(scene.repos, scene.custom, "main.txt", b"main\n", "Main")
    scene.git("merge", "-q", "--no-ff", "-m", "Combine", "side")
    assert refused(scene, scene.head(), gitundo.NO_EARLIER_VERSION) == gittexts.UNDO_COMBINING
    scene.undo(aside)  # the single commit of the other side, as that sentence says
    assert not (scene.custom / "side.txt").exists() and (scene.custom / "main.txt").exists()


def test_work_that_is_not_committed_is_never_overwritten(scene):
    deleted = scene.delete("LM324N")
    (scene.custom / AMPLIFIER).write_bytes(SAVED)
    text = refused(scene, deleted, gitsync.UNCOMMITTED)
    assert text.startswith("Nothing was changed. These files have changes that are not committed") and AMPLIFIER in text
    scene.git("checkout", "--", AMPLIFIER)
    for rel, ignored in ((LM324N[1], False), (LM324N[2], True)):  # an untracked file, and one the ignore rules hide
        if ignored:
            exclude = gitfixtures.git_path(scene.repos, scene.custom, "info/exclude")
            exclude.parent.mkdir(exist_ok=True)
            exclude.write_text("*.step\n", encoding="utf-8")
        (scene.custom / rel).write_bytes(SAVED)
        text = refused(scene, deleted, gitsync.UNCOMMITTED)
        assert rel in text and ("Move or rename it, then try again." in text) is ignored  # Commit Changes does not list that one
        (scene.custom / rel).unlink()
    (scene.custom / "marked.txt").write_bytes(b"mine\n")
    scene.git("add", "marked.txt")
    assert "marked.txt. Commit them first" in refused(scene, deleted, gitsync.UNCOMMITTED)
    scene.git("reset", "-q", "--", "marked.txt")
    assert isinstance(scene.plan(deleted), gitundo.UndoPlan)  # an untracked file elsewhere stands in nobody's way


def test_a_file_held_open_no_name_an_unfinished_step_and_no_branch(scene, monkeypatch):
    deleted = scene.delete("LM324N")
    with locked_file(scene.custom / AMPLIFIER):
        planned = scene.plan(deleted)
        assert planned.kind == gitsync.FILES_IN_USE and AMPLIFIER in planned.text
    for name in ("user.name", "user.email"):
        scene.git("config", "--unset", name)
    scene.git("config", "user.useConfigOnly", "true")
    monkeypatch.setattr(gitops, "identity_known", lambda *_: False)  # the account's own settings may name the user
    assert refused(scene, deleted, gitsync.NO_IDENTITY) == f"Nothing was changed. {gittexts.IDENTITY_UNKNOWN}"
    marker = gitfixtures.git_path(scene.repos, scene.custom, "REVERT_HEAD")
    marker.write_text(deleted + "\n", encoding="ascii")
    assert refused(scene, deleted, gitsync.UNFINISHED) == gittexts.UNFINISHED_STEP
    marker.unlink()
    scene.git("switch", "-q", "--detach")
    assert refused(scene, deleted, gitsync.NOT_ON_A_BRANCH) == gittexts.UNDO_NOT_ON_A_BRANCH


def test_a_footprint_or_model_another_part_uses_now_stays(scene):
    """A part of another library was linked to the footprint since, committed or not; a library nobody can read counts too."""
    imported = scene.git("log", "--format=%H", "--diff-filter=A", "--", LM324N[1]).strip()
    regulator = (scene.custom / REGULATOR).read_bytes()
    user = atomic_lib((atomic_part("OTHER", replace={"Footprint": f"{ATOMIC_FOOTPRINTS}:LM324N"}),))
    (scene.custom / REGULATOR).write_bytes(user)
    text = refused(scene, imported, gitundo.STILL_USED)
    assert LM324N[1] in text and "but OTHER still uses it. Delete that part first (Libraries > Delete Part...)" in text
    scene.commit_all()
    assert refused(scene, imported, gitundo.STILL_USED) == text
    (scene.custom / REGULATOR).write_bytes(b"(kicad_symbol_lib (damaged")
    text = refused(scene, imported, gitundo.STILL_USED)
    assert f"{REGULATOR_LIBRARY} could not be read, so a part in it may still use it." in text
    (scene.custom / REGULATOR).write_bytes(regulator)
    assert isinstance(scene.plan(imported), gitundo.UndoPlan)


def test_files_git_lfs_keeps_elsewhere(scene):
    pointer = b"version https://git-lfs.github.com/spec/v1\noid sha256:" + b"0" * 64 + b"\nsize 12\n"
    commit = commit_file(scene.repos, scene.custom, "3DModels/big.step", pointer, "Big")
    assert "Git LFS" in refused(scene, commit, gitsync.LFS_FILES)


def test_a_script_of_the_user_can_refuse_the_commit_and_never_changes_what_it_holds(scene):
    deleted = scene.delete("LM324N")
    before = scene.state()
    write_hook(scene.repos, scene.custom, "pre-commit", f'#!/bin/sh\ntest -f "{LM324N[1]}" && echo "not today" >&2\nexit 1\n')
    outcome = gitundo.undo_commit(scene.root, deleted)
    assert (outcome.kind, outcome.text, outcome.output) == (gitsync.UPDATE_FAILED, gittexts.UNDO_FAILED, ("not today",))
    write_hook(scene.repos, scene.custom, "pre-commit", "#!/bin/sh\nexit 1\n")  # it says nothing: no word of Git to show
    outcome = gitundo.undo_commit(scene.root, deleted)
    assert outcome.text == gittexts.UNDO_FAILED_SILENT and "a script that checks commits" in outcome.text and not outcome.output
    write_hook(scene.repos, scene.custom, "pre-commit", "#!/bin/sh\necho more > more.txt\ngit add more.txt\n")
    outcome = gitundo.undo_commit(scene.root, deleted)
    assert outcome.text == gittexts.UNDO_FAILED and outcome.output == (gittexts.UNDO_OTHER_COMMIT,)
    assert scene.state() == before


# -- what somebody saves while the undo runs stays (T-22-75) --------------------------------------------------------------------

TRIGGER = "zz_last.trigger"  # Git replaces it last: its filter is a program that runs while Git writes
WHILE_COMMITTING = "while the new commit is made"
BEFORE_GIT_ADDS = "before Git adds the files that come back"
BEFORE_GIT_REPLACES = "before Git replaces a file"
WHILE_GIT_WRITES = "while Git writes"
BEFORE_GIT_FAILS = "while Git writes and then fails"
WHILE_PUTTING_BACK = "while the files are put back"


class UndoWorld(World):
    """The World of the Pull tests after the Pull, with the user's own files beside it: its commit `News` is undone.

    The undo brings DELETED back, gives CHANGED its earlier version and removes ADDED.
    """

    def __init__(self, root: Path, factory, *, autocrlf: bool = False):
        super().__init__(root, factory, combine=False, autocrlf=autocrlf)
        self.repos.git(self.custom, "fetch", "-q", "origin")
        self.repos.git(self.custom, "merge", "-q", "--ff-only", self.tip)
        self.news, self.earlier = self.tip, self.before
        self.before, self.earlier_files, self.old_files = self.news, self.old_files, self.files_of_the_update()

    def undo(self, before_call=None):
        def runner(argv, **options):
            where = argv.index("-C")
            if before_call is not None:
                before_call(list(argv[where + 2:]), Path(argv[where + 1]).resolve() == self.custom.resolve())
            return subprocess.run(argv, **options)

        return gitundo.undo_commit(self.repos.parent, self.news, git=gitsync.SyncGit(Path(GIT), runner=runner))


def play(world: UndoWorld, moment: str, target: str):
    """Undo, and save `target` at exactly that moment."""
    done: list[int] = []

    def once():
        if not done:
            done.append(1)
            world.act(target, "save")

    if moment in (WHILE_GIT_WRITES, BEFORE_GIT_FAILS):
        world.filter(target, "save", fails=moment == BEFORE_GIT_FAILS)
        return world.undo()
    if moment == WHILE_PUTTING_BACK:
        world.filter("", "", fails=True)
    merged: list[int] = []

    def before_call(call, in_custom):
        starts = {WHILE_COMMITTING: ["commit"], BEFORE_GIT_ADDS: ["read-tree", "-m"], BEFORE_GIT_REPLACES: ["merge", "--ff-only"]}
        if moment != WHILE_PUTTING_BACK and call[: len(starts[moment])] == starts[moment]:
            once()
        elif moment == WHILE_PUTTING_BACK and merged and call[0] == "reset":
            once()
        if call[0] == "merge" and in_custom:
            merged.append(1)

    outcome = world.undo(before_call)
    assert done, "the moment never came"
    return outcome


@pytest.mark.parametrize("target", [CHANGED, DELETED, ADDED], ids=["goes back", "comes back", "goes away"])
@pytest.mark.parametrize("moment", [
    WHILE_COMMITTING, BEFORE_GIT_ADDS, BEFORE_GIT_REPLACES, WHILE_GIT_WRITES, BEFORE_GIT_FAILS, WHILE_PUTTING_BACK,
])
def test_what_the_user_saves_during_the_undo_stays(tmp_path, tmp_path_factory, moment, target):
    world = UndoWorld(tmp_path / "world", tmp_path_factory)
    outcome = play(world, moment, target)
    now = world.files_of_the_update()
    assert now[target] == SAVED, outcome.text
    for rel, data in world.own.items():
        assert (world.custom / rel).read_bytes() == data, rel
    moved = world.head() != world.before
    whole = world.earlier_files if moved else world.old_files  # every other file is of one version
    assert {rel: data for rel, data in now.items() if rel != target} == {rel: data for rel, data in whole.items() if rel != target}
    assert world.status() == {"my_notes.txt", "notes/kept.txt", target}
    assert outcome.ok is moved and target in (outcome.note if moved else outcome.text)
    said = f"{outcome.text} {outcome.note}"
    assert "undo" in said.lower() and "pull" not in said.lower() and "update" not in said.lower()
    assert moved or moment in (BEFORE_GIT_FAILS, WHILE_PUTTING_BACK) or said.startswith("Nothing was changed.")
    assert not gitfixtures.git_path(world.repos, world.custom, "index.lock").exists()


def test_an_undo_git_cannot_finish_is_put_back_and_works_the_next_time(tmp_path, tmp_path_factory):
    world = UndoWorld(tmp_path / "world", tmp_path_factory, autocrlf=True)
    world.filter("", "", fails=True)
    outcome = world.undo()
    assert outcome.kind == gitsync.UPDATE_FAILED and outcome.text == gittexts.UNDO_PUT_BACK and outcome.output
    assert world.files_of_the_update() == world.old_files and world.head() == world.before
    world.repos.git(world.custom, "config", "filter.watch.smudge", "cat")
    assert world.undo().kind == gitsync.UNDONE
    assert world.files_of_the_update() == world.earlier_files


def test_an_undo_of_a_commit_the_other_computer_made_reaches_it(scene):
    """Two computers: what one deleted and sent, the other brings back and sends."""
    bare = make_remote_for(scene.repos, shared=True)
    other = second_clone(scene.repos, bare)
    there = scene.files()
    gone = other.change({AMPLIFIER: atomic_lib((atomic_part("LM358N_NOPB"),))}, delete=LM324N[1:], message="Remove LM324N")
    assert gitsync.pull(scene.root, git=gitfixtures.sync_git()).kind == gitsync.PULLED
    scene.undo(gone)
    assert scene.files() == there
    assert gitsync.push(scene.root, git=gitfixtures.sync_git()).kind == gitsync.PUSHED
    scene.repos.git(other.folder, "pull", "-q", "--ff-only", "origin", "main")
    assert (other.folder / LM324N[2]).read_bytes() == there[LM324N[2]]
