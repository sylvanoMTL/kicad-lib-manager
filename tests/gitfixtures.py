"""Throwaway git repositories for the Phase 6 commit step (plain helper module, not collected).

make_superproject builds, under one folder, two bare remotes, a parent repo and a Custom
submodule that mirror the real layout (Custom/ is a submodule of the parent). Every repo gets
repo-local identity, signing and line-ending config, because the app's run_git removes
GIT_CONFIG_GLOBAL and GIT_CONFIG_NOSYSTEM from its environment: only repo-local config keeps
the tests independent of the machine they run on.
"""

import hashlib
import os
import shutil
import stat
import subprocess
import sys
import time
from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import pytest
from zipfixtures import (
    CURRENT_ATOMIC_SYMBOL_LIBS,
    CURRENT_CUSTOM_FOOTPRINT_LIBS,
    CURRENT_CUSTOM_SYMBOL_LIBS,
    STEP_BYTES,
    footprint_library_for,
    symbol_lib,
)

from customfixtures import ATOMIC_FOOTPRINTS, atomic_lib, atomic_part
from installfixtures import vendor_footprint

from kicad_lib_manager import collection
from kicad_lib_manager.gitops import GitContext
from kicad_lib_manager.importer import commit_step
from kicad_lib_manager.importer.commit_plan import CommitFile, CommitPlan, kind_of
from kicad_lib_manager.importer.plan import MODEL_DIR_VAR

# The Atomic_ install targets of the scratch Custom/, beside the v1 mirror of the live tree: the nine
# Phase 13 libraries plus the second connector library the commit tests edit in place
ATOMIC_COMMIT_SYMBOL_LIBS = (*CURRENT_ATOMIC_SYMBOL_LIBS, "Atomic_Connector_Audio")
ATOMIC_COMMIT_FOOTPRINT_LIBS = tuple(dict.fromkeys(footprint_library_for(name) for name in ATOMIC_COMMIT_SYMBOL_LIBS))

GIT = shutil.which("git")
requires_git = pytest.mark.skipif(GIT is None, reason="git is not on PATH")


@dataclass
class GitRepos:
    root: Path
    parent: Path
    custom: Path
    custom_remote: Path
    parent_remote: Path
    env: dict

    def git(self, cwd: Path, *args: str, check: bool = True, input=None) -> str:
        """Run git in cwd with the isolated environment and return stdout; raise on a failure when check is set."""
        if isinstance(input, str):
            input = input.encode("utf-8")
        run = subprocess.run(
            [GIT, "-c", "protocol.file.allow=always", *args],
            cwd=cwd,
            env=self.env,
            capture_output=True,
            input=input,
            timeout=120,
        )
        out = run.stdout.decode("utf-8", errors="replace")
        if check and run.returncode != 0:
            err = run.stderr.decode("utf-8", errors="replace")
            raise AssertionError(f"git {' '.join(args)} failed in {cwd} (exit {run.returncode}): {err}")
        return out


def populate_custom(custom: Path) -> None:
    """Write the v1 Custom/ library names and the Atomic_ install targets: symbol libraries, footprint folders and an empty model folder."""
    (custom / "Symbols").mkdir(parents=True, exist_ok=True)
    for name in (*CURRENT_CUSTOM_SYMBOL_LIBS, *ATOMIC_COMMIT_SYMBOL_LIBS):
        (custom / "Symbols" / f"{name}.kicad_sym").write_bytes(symbol_lib((name,)))
    # git drops empty folders, and the planner refuses a Custom without Symbols/ and Footprints/
    for name in (*CURRENT_CUSTOM_FOOTPRINT_LIBS, *ATOMIC_COMMIT_FOOTPRINT_LIBS):
        pretty = custom / "Footprints" / f"{name}.pretty"
        pretty.mkdir(parents=True, exist_ok=True)
        (pretty / ".gitkeep").write_bytes(b"")
    (custom / "3DModels").mkdir(parents=True, exist_ok=True)
    (custom / "3DModels" / ".gitkeep").write_bytes(b"")
    (custom / ".gitignore").write_bytes(b"*.bak\n*.tmp\n")


def _local_config(repos: GitRepos, repo: Path, autocrlf: bool) -> None:
    for key, value in (
        ("user.name", "Fixture User"),
        ("user.email", "fixture@example.invalid"),
        ("commit.gpgsign", "false"),
        ("core.autocrlf", "true" if autocrlf else "false"),
    ):
        repos.git(repo, "config", key, value)
    # a copy of the session template still names the template's hooks folder; drop it so --git-path answers for this repo
    repos.git(repo, "config", "--unset", "core.hooksPath", check=False)
    hooks = Path(repos.git(repo, "rev-parse", "--git-path", "hooks").strip())
    if not hooks.is_absolute():
        hooks = repo / hooks
    repos.git(repo, "config", "core.hooksPath", hooks.resolve().as_posix())


def _repos(root: Path) -> GitRepos:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=str(root / "gitconfig"), GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")
    return GitRepos(
        root=root,
        parent=root / "parent",
        custom=root / "parent" / "Custom",
        custom_remote=root / "custom_remote.git",
        parent_remote=root / "parent_remote.git",
        env=env,
    )


def _build(root: Path, autocrlf: bool, populate, remote_branch: str = "main") -> GitRepos:
    """Create the remotes, the parent clone and the initialised Custom submodule; Custom stays detached.

    remote_branch names the only branch of the Custom remote (the parent remote always uses main).
    """
    crlf = "true" if autocrlf else "false"
    (root / "gitconfig").write_text(
        "[user]\n\tname = Fixture User\n\temail = fixture@example.invalid\n"
        "[init]\n\tdefaultBranch = main\n"
        f"[commit]\n\tgpgsign = false\n[core]\n\tautocrlf = {crlf}\n",
        encoding="utf-8",
    )
    repos = _repos(root)
    for remote, branch in ((repos.custom_remote, remote_branch), (repos.parent_remote, "main")):
        repos.git(root, "init", "--bare", "-b", branch, str(remote))

    seed_custom = root / "seed_custom"
    repos.git(root, "clone", str(repos.custom_remote), str(seed_custom))
    populate(seed_custom)
    repos.git(seed_custom, "add", "-A")
    repos.git(seed_custom, "commit", "-m", "Seed Custom")
    repos.git(seed_custom, "push", "origin", f"HEAD:{remote_branch}")

    seed_parent = root / "seed_parent"
    repos.git(root, "clone", str(repos.parent_remote), str(seed_parent))
    (seed_parent / "README.md").write_text("Parent fixture\n", encoding="utf-8")
    repos.git(seed_parent, "add", "README.md")
    repos.git(seed_parent, "submodule", "add", repos.custom_remote.as_posix(), "Custom")
    repos.git(seed_parent, "commit", "-m", "Add Custom")
    repos.git(seed_parent, "push", "origin", "HEAD:main")

    repos.git(root, "clone", str(repos.parent_remote), str(repos.parent))
    repos.git(repos.parent, "submodule", "update", "--init")
    for repo in (repos.parent, repos.custom):
        _local_config(repos, repo, autocrlf)
    return repos


_root: Path | None = None
# Seconds a worker waits for another worker's build; below the 300 s test timeout, so a dead builder is a clear failure
_TEMPLATE_WAIT = 240.0


def set_template_root(root: Path) -> None:
    """Name the folder that holds this run's git templates (tests/conftest.py sets it once per process)."""
    global _root
    _root = Path(root)


_current_item = None


def set_current_item(item) -> None:
    """Name the running pytest item (tests/conftest.py sets it before each test's fixtures are set up)."""
    global _current_item
    _current_item = item


def _require_slow() -> None:
    """Fail at once, before any git work, when the running test builds a real repository without the slow mark."""
    if _current_item is None:
        if "PYTEST_CURRENT_TEST" in os.environ:
            raise AssertionError("gitfixtures cannot see the running test: import gitfixtures at the top of the test module")
        return
    if _current_item.get_closest_marker("slow") is None:
        raise AssertionError(f"{_current_item.nodeid} builds a real git repository: mark it @pytest.mark.slow")


def _force_remove(func, path, _exc):
    """Clear the read-only bit and retry: .git/objects files are read-only on Windows."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove_tree(folder: Path) -> None:
    """Delete a folder holding a git repository, read-only object files included (shutil.rmtree alone fails on Windows)."""
    shutil.rmtree(folder, onexc=_force_remove)


def _template(autocrlf: bool) -> Path:
    """A built superproject shared by every worker of the run; the first caller builds it, the others wait and copy.

    The done marker and the lock sit beside the folder (never inside it, so the copy in make_superproject does
    not take them). The marker is written last: a reader never sees a half-built template, and a failed build
    leaves no marker, so the next caller rebuilds. Publishing is by marker, not by renaming the folder, because
    Windows can refuse a rename while the virus scanner reads the new tree.
    """
    if _root is None:
        raise AssertionError("no git template root: tests/conftest.py did not run (load it with -p conftest in a child run)")
    name = "template_crlf" if autocrlf else "template_lf"
    folder = _root / name
    done = _root / f"{name}.done"
    lock = _root / f"{name}.lock"
    _root.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + _TEMPLATE_WAIT
    while not done.exists():
        try:
            handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except (FileExistsError, PermissionError) as busy:
            # Windows answers PermissionError, not FileExistsError, for a lock that is deleted but still held open
            # by the virus scanner or the indexer; anywhere else a PermissionError is a real fault
            if isinstance(busy, PermissionError) and sys.platform != "win32":
                raise
            if time.monotonic() > deadline:
                raise AssertionError(
                    f"waited {_TEMPLATE_WAIT:g} s for the git template lock {lock} ({type(busy).__name__}): "
                    "the worker that held it died; delete it and rerun"
                ) from None
            time.sleep(0.25)
            continue
        try:
            # another worker may have finished between the marker check and taking the lock
            if not done.exists():
                # a failed earlier build left a half-built tree; git's read-only objects need remove_tree, or mkdir fails
                if folder.exists():
                    remove_tree(folder)
                folder.mkdir()
                _build(folder, autocrlf, populate_custom)
                done.write_text("done\n", encoding="utf-8")
                log = os.environ.get("GITFIXTURES_BUILD_LOG")
                if log:
                    with open(log, "a", encoding="utf-8") as stream:
                        stream.write(f"{name} {os.getpid()}\n")
        finally:
            os.close(handle)
            try:
                lock.unlink(missing_ok=True)
            except OSError:
                # must not replace the build's own error; a leftover lock is harmless once the done marker
                # exists, because waiters leave the loop on the marker
                pass
    return folder


def make_superproject(
    root: Path,
    *,
    custom_branch: str | None = "main",
    autocrlf: bool = False,
    populate=populate_custom,
    remote_branch: str = "main",
) -> GitRepos:
    """Build the bare remotes, the parent repo and its Custom submodule under root.

    custom_branch is the branch Custom is switched to; None leaves the detached HEAD that
    `submodule update` produces. The default populate is built once per run and shared by every worker, then copied;
    after the copy every absolute path in the repo config is pointed at the copy.
    remote_branch renames the Custom remote's only branch (for a Custom with neither main nor origin/main).
    """
    _require_slow()
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    if populate is populate_custom and remote_branch == "main":
        shutil.copytree(_template(autocrlf), root, dirs_exist_ok=True, ignore=shutil.ignore_patterns("seed_*"))
        repos = _repos(root)
        repos.git(repos.parent, "config", "remote.origin.url", repos.parent_remote.as_posix())
        repos.git(repos.parent, "config", "submodule.Custom.url", repos.custom_remote.as_posix())
        repos.git(repos.custom, "config", "remote.origin.url", repos.custom_remote.as_posix())
        for repo in (repos.parent, repos.custom):
            _local_config(repos, repo, autocrlf)
    else:
        repos = _build(root, autocrlf, populate, remote_branch)
    if custom_branch is not None:
        repos.git(repos.custom, "switch", custom_branch)
    return repos


def remote_refs(repos: GitRepos) -> dict[str, str]:
    """Every ref of both bare remotes as {"custom:<ref>": sha, "parent:<ref>": sha}."""
    found: dict[str, str] = {}
    for label, remote in (("custom", repos.custom_remote), ("parent", repos.parent_remote)):
        out = repos.git(remote, "for-each-ref", "--format=%(refname) %(objectname)")
        for line in out.splitlines():
            ref, _, sha = line.partition(" ")
            found[f"{label}:{ref}"] = sha
    return found


def _kind_of(rel: str) -> str:
    """The install op kind for a Custom-relative path."""
    if rel.startswith("Symbols/"):
        return "symbol_lib"
    if rel.startswith("3DModels/"):
        return "model"
    return "footprint"


def import_files(
    repos: GitRepos,
    files: Mapping[str, bytes],
    *,
    library: str = "Atomic_Battery_Management",
    symbol: str = "PART1",
    vendor: str = "Ultra Librarian",
    package: str = "ul_PART1.zip",
    new_library: bool = False,
) -> CommitPlan:
    """Stand in for an install: write files (Custom-relative posix path -> bytes) and return their CommitPlan.

    base_sha256 is the hash of what was on disk before (None for a new file), expected_sha256 the
    hash of what was written, exactly as the real install records them.
    """
    commit_files = []
    for rel, data in files.items():
        path = repos.custom / rel
        base = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        kind = _kind_of(rel)
        # like a real install: the written bytes are kept for the "changed since install" diff, except for a model
        commit_files.append(
            CommitFile(
                rel, f"Custom/{rel}", path, kind, hashlib.sha256(data).hexdigest(), base,
                installed=None if kind == "model" else data,
            )
        )
    return CommitPlan(
        repo_root=repos.parent,
        custom_dir=repos.custom,
        custom_rel="Custom",
        files=tuple(commit_files),
        library=library,
        new_library=new_library,
        symbol=symbol,
        footprint=f"{footprint_library_for(library)}:FP1",
        model=None,
        vendor=vendor,
        package=package,
        date="2026-10-22",
        overwrite=False,
        backup_dir=None,
        issues=(),
    )


# -- a new collection, as the owner's hand test made one (Phase 22) ------------------------------------

AMPLIFIER_LIBRARY = "Atomic_Amplifier_Operational"
REGULATOR_LIBRARY = "Atomic_Regulator_Linear"


def write_atomic_part(custom: Path, library: str, name: str, others: tuple[str, ...] = ()) -> list[str]:
    """Write the library file holding `others` and then `name`, the part's footprint and its 3D model.

    Every symbol passes the atomic rule: its Footprint is Atomic_Footprints:<its name> and that footprint
    links ${CUSTOM_3DMODEL_DIR}/<its name>.step, which exists. Returns the three paths relative to
    Custom, library file first.
    """
    symbols = tuple(
        atomic_part(part, replace={"Footprint": f"{ATOMIC_FOOTPRINTS}:{part}"}) for part in (*others, name)
    )
    lib_rel = f"Symbols/{library}.kicad_sym"
    fp_rel = f"Footprints/{ATOMIC_FOOTPRINTS}.pretty/{name}.kicad_mod"
    model_rel = f"3DModels/{name}.step"
    (custom / lib_rel).write_bytes(atomic_lib(symbols))
    (custom / fp_rel).write_bytes(vendor_footprint(name, models=(f"{MODEL_DIR_VAR}/{name}.step",)))
    (custom / model_rel).write_bytes(STEP_BYTES)
    return [lib_rel, fp_rel, model_rel]


def plan_of(repos: GitRepos, rels: list[str], *, message: str = "Add parts") -> CommitPlan:
    """A CommitPlan for files already written under Custom, as an install would hand it over (hashes of the bytes now)."""
    files = []
    for rel in rels:
        path = repos.custom / rel
        data = path.read_bytes()
        files.append(CommitFile(rel, f"Custom/{rel}", path, kind_of(rel), hashlib.sha256(data).hexdigest(), None))
    return CommitPlan(
        repo_root=repos.parent, custom_dir=repos.custom, custom_rel="Custom", files=tuple(files),
        library="Custom", new_library=False, symbol="", footprint=None, model=None, vendor="Custom", package=None,
        date="2026-12-07", overwrite=False, backup_dir=None, issues=(), message=message,
    )


def make_new_collection(root: Path, *, autocrlf: bool = False, commit_first: bool = True) -> tuple[GitRepos, Path]:
    """The case the owner met: a new collection whose first commit holds LM358N_NOPB, then two more parts imported.

    Runs the app's own create_collection (Custom on branch main, nothing committed), sets a repository-local
    identity, writes LM358N_NOPB (symbol, footprint, 3D model) and commits those three files through run_commit
    (commit_first False leaves them uncommitted: a branch with no commit yet), then adds LM324N to the same
    library file and MCP1703T-1202E_CB to Atomic_Regulator_Linear with their own footprints and 3D models.
    Returns the GitRepos (parent is the collection root, custom its Custom) and the collection root.
    """
    _require_slow()
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    (root / "gitconfig").write_text("", encoding="utf-8")
    target = root / "Libs"
    issues = collection.create_collection(target, GitContext(Path(GIT)), app_dir=root / "app", environ={})
    assert issues == [], issues
    repos = GitRepos(
        root=root, parent=target, custom=target / "Custom", custom_remote=root / "none.git",
        parent_remote=root / "none_parent.git", env=_repos(root).env,
    )
    _local_config(repos, repos.custom, autocrlf)
    first = write_atomic_part(repos.custom, AMPLIFIER_LIBRARY, "LM358N_NOPB")
    if commit_first:
        outcome = commit_step.run_commit(
            plan_of(repos, first), "Add LM358N_NOPB to Atomic_Amplifier_Operational", False, git=GitContext(Path(GIT))
        )
        assert outcome.committed and not outcome.failed, outcome.issues
    write_atomic_part(repos.custom, AMPLIFIER_LIBRARY, "LM324N", others=("LM358N_NOPB",))
    write_atomic_part(repos.custom, REGULATOR_LIBRARY, "MCP1703T-1202E_CB")
    return repos, target


# -- detached-HEAD helpers (fixtures may use any git command: they are not the app) --------------------


def detach(repos: GitRepos, rev: str = "HEAD") -> None:
    """Detach Custom's HEAD at rev."""
    repos.git(repos.custom, "switch", "--detach", rev)


def commit_file(repos: GitRepos, repo: Path, rel: str, data: bytes, message: str) -> str:
    """Write data to repo/rel, commit only that file and return the full commit hash."""
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    repos.git(repo, "add", "--", rel)
    repos.git(repo, "commit", "-m", message, "--", rel)
    return repos.git(repo, "rev-parse", "HEAD").strip()


def advance_remote_main(repos: GitRepos, n: int = 1) -> str:
    """Add n commits to the Custom remote's main from a throwaway clone, then fetch them into Custom.

    Returns the new tip. Custom's local main is left where it was, so it falls behind origin/main.
    """
    clone = repos.root / "advance_clone"
    repos.git(repos.root, "clone", str(repos.custom_remote), str(clone))
    for number in range(1, n + 1):
        commit_file(repos, clone, f"advance_{number}.txt", f"{number}\n".encode(), f"Remote commit {number}")
    repos.git(clone, "push", "origin", "HEAD:main")
    tip = repos.git(clone, "rev-parse", "HEAD").strip()
    repos.git(repos.custom, "fetch", "origin")
    shutil.rmtree(clone, ignore_errors=True)
    return tip


def delete_local_branch(repos: GitRepos, name: str) -> None:
    """Delete a local branch of Custom (it must not be checked out)."""
    repos.git(repos.custom, "branch", "-D", name)


# -- availability and layout helpers (Phase 6 plan 05) -----------------------------------------------


def git_path(repos: GitRepos, repo: Path, name: str) -> Path:
    """Where git keeps `name` for repo (rev-parse --git-path); a relative answer is taken from repo."""
    found = Path(repos.git(repo, "rev-parse", "--git-path", name).strip())
    return found if found.is_absolute() else repo / found


def write_hook(repos: GitRepos, repo: Path, name: str, script: str) -> Path:
    """Install a git hook script in repo (LF endings, executable where that means something).

    Git for Windows runs the script with its bundled sh, so no chmod is needed there (RESEARCH Pitfall 7).
    """
    hook = git_path(repos, repo, "hooks") / name
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_bytes(script.replace("\r\n", "\n").encode("utf-8"))
    if os.name != "nt":
        hook.chmod(0o755)
    return hook


def start_merge_conflict(repos: GitRepos, repo: Path, rel: str) -> None:
    """Leave repo in the middle of a merge that stopped on a conflict in rel (a tracked file).

    Two branches change rel differently; the merge exits non-zero and MERGE_HEAD stays.
    """
    base = repos.git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    repos.git(repo, "switch", "-c", "conflict_side")
    commit_file(repos, repo, rel, b"side\n", "Side change")
    repos.git(repo, "switch", base)
    commit_file(repos, repo, rel, b"base\n", "Base change")
    repos.git(repo, "merge", "conflict_side", check=False)


def clone_parent_without_submodule(repos: GitRepos, name: str = "plain_clone") -> Path:
    """A fresh clone of the parent remote with no `submodule update`: Custom/ is an empty folder."""
    clone = repos.root / name
    repos.git(repos.root, "clone", str(repos.parent_remote), str(clone))
    return clone


def make_worktree(repos: GitRepos, name: str = "wt", branch: str = "feature/x", *, autocrlf: bool = False) -> GitRepos:
    """A linked worktree of the parent on a new branch, with its own initialised Custom on main.

    The worktree's Custom keeps its git directory under the parent's .git/worktrees/<name>/modules/Custom,
    the layout of the real checkout. The returned GitRepos points parent and custom into the worktree.
    """
    _require_slow()
    wt = repos.root / name
    repos.git(repos.parent, "worktree", "add", str(wt), "-b", branch)
    repos.git(wt, "submodule", "update", "--init")
    found = GitRepos(
        root=repos.root,
        parent=wt,
        custom=wt / "Custom",
        custom_remote=repos.custom_remote,
        parent_remote=repos.parent_remote,
        env=repos.env,
    )
    for repo in (found.parent, found.custom):
        _local_config(found, repo, autocrlf)
    found.git(found.custom, "switch", "main")
    return found


# -- a remote for the network steps (Phase 22-14): a local bare repository that stands in for the user's repository ------

REMOTE_ADDRESS = "https://example.invalid/example-owner/example-parts.git"


def make_remote_for(repos: GitRepos, *, shared: bool = False, later: int = 0, branch: str = "main") -> Path:
    """Link Custom to a new bare repository in the test folder and return it.

    Custom's remote reads `REMOTE_ADDRESS` (an https address the app accepts, so its checks run as in real use) and
    Git rewrites that address to the bare folder through `url.<folder>.insteadOf`: no process ever leaves the machine.
    The bare repository starts empty; `shared` pushes Custom's current history into it, and `later` then adds that many
    commits to it from a throwaway clone, so the remote holds commits Custom does not have. The old local remote of the
    fixture is replaced and Custom has no other address.
    """
    _require_slow()
    bare = repos.root / "linked_remote.git"
    repos.git(repos.root, "init", "--bare", "-b", branch, str(bare))
    if shared:
        repos.git(repos.custom, "push", str(bare), f"HEAD:refs/heads/{branch}")
    if later:
        clone = repos.root / "linked_remote_clone"
        repos.git(repos.root, "clone", str(bare), str(clone))
        _local_config(repos, clone, False)
        for number in range(1, later + 1):
            commit_file(repos, clone, f"later_{number}.txt", f"{number}\n".encode(), f"Remote commit {number}")
        repos.git(clone, "push", "origin", f"HEAD:{branch}")
        remove_tree(clone)
    repos.git(repos.custom, "config", "remote.origin.url", REMOTE_ADDRESS)
    repos.git(repos.custom, "config", "--unset-all", "remote.origin.pushurl", check=False)
    repos.git(repos.custom, "config", f"url.{bare.as_posix()}.insteadOf", REMOTE_ADDRESS)
    return bare


def sync_git():
    """A SyncGit for the real git of the test machine, with the test-only permission for local addresses."""
    from kicad_lib_manager.gitsync import SyncGit

    return SyncGit(Path(GIT), allow_file=True)


# -- another computer (Phase 22-16): a second working copy of the linked remote, for the commits a Pull brings --------------


class SecondClone:
    """Another working copy of a bare remote: it adds, changes and deletes files, commits and sends them (slow tests only)."""

    def __init__(self, repos: GitRepos, folder: Path, branch: str):
        self.repos = repos
        self.folder = folder
        self.branch = branch

    def write(self, rel: str, data: bytes | str) -> None:
        path = self.folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)

    def delete(self, rel: str) -> None:
        (self.folder / rel).unlink()

    def commit(self, message: str) -> str:
        """Commit everything that changed (added, changed, deleted) and return the full commit id."""
        self.repos.git(self.folder, "add", "-A")
        self.repos.git(self.folder, "commit", "-m", message)
        return self.tip()

    def push(self) -> None:
        self.repos.git(self.folder, "push", "origin", f"HEAD:{self.branch}")

    def tip(self) -> str:
        return self.repos.git(self.folder, "rev-parse", "HEAD").strip()

    def change(self, files: Mapping[str, bytes | str] | None = None, *, delete=(), message: str = "Remote change") -> str:
        """Write `files`, delete `delete`, commit and send them in one go; returns the new commit id."""
        for rel, data in (files or {}).items():
            self.write(rel, data)
        for rel in delete:
            self.delete(rel)
        sha = self.commit(message)
        self.push()
        return sha


def second_clone(repos: GitRepos, bare: Path, *, name: str = "second_clone", branch: str = "main") -> SecondClone:
    """Clone the linked remote `bare` (make_remote_for's return value) into the test folder as another computer's copy."""
    _require_slow()
    folder = repos.root / name
    repos.git(repos.root, "clone", str(bare), str(folder))
    _local_config(repos, folder, False)
    repos.git(folder, "checkout", "-B", branch, f"origin/{branch}")
    return SecondClone(repos, folder, branch)


@contextmanager
def locked_file(path: Path):
    """Hold a file open without sharing, so no other process can write, replace or delete it while the block runs.

    Windows: CreateFileW with a share mode of 0 (the way a program that has the file open exclusively holds it); the
    open for writing a Pull tries first then fails, and so would Git's own replacing. Elsewhere there is no such lock,
    so the file's folder is made read-only instead (a write into it, and a delete, fail).
    """
    path = Path(path)
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CreateFileW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
        ]
        generic_read_write, open_existing, normal = 0xC0000000, 3, 0x80
        handle = kernel.CreateFileW(str(path), generic_read_write, 0, None, open_existing, normal, None)
        if handle in (None, wintypes.HANDLE(-1).value):
            raise OSError(ctypes.get_last_error(), f"could not lock {path}")
        try:
            yield path
        finally:
            kernel.CloseHandle(handle)
    else:
        folder = path.parent
        mode = folder.stat().st_mode
        folder.chmod(stat.S_IRUSR | stat.S_IXUSR)
        try:
            yield path
        finally:
            folder.chmod(mode)
