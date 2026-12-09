"""The only module that starts a git process (Phase 6, GIT-05).

Every git call goes through run_git: a fixed argv shape, no shell, no inherited GIT_* variable except the author and committer name and email
and a subcommand allow-list that holds nothing which talks to another repository.
Hooks always run and --no-verify is never passed (D-06). Decisions use exit codes and plumbing
output, never stderr text. Qt-free; imports only models and procs (the one process starter).
"""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from .models import Issue, Severity
from .procs import nobody_has_open, run_process, run_to_end, runs_since_before

ALLOWED_SUBCOMMANDS = frozenset({
    "--version", "rev-parse", "symbolic-ref", "status", "merge-base", "rev-list", "log", "ls-tree",
    "cat-file", "var", "add", "reset", "switch", "commit", "ls-files", "diff-tree", "check-ignore",
    "check-attr",  # Phase 22-28: which files of an update Git LFS keeps; it reads only
    "hash-object",  # Phase 22-32: same_as_last_commit only, never with -w, so nothing is written
    "tag",  # Phase 13 MIG-01: the pre-atomic recovery tag only, a lightweight tag the code names, never -f/--force
    "init",  # Phase 15 ROOT-06: a new collection's Custom repo only, never a clone, never a remote
})
DEFAULT_TIMEOUT = 30.0
COMMIT_TIMEOUT = 300.0  # hooks can be slow
MIN_GIT_VERSION = (2, 25)  # --pathspec-from-file; assumed to appear in 2.25 (RESEARCH A4), so older git is refused
INIT_MIN_VERSION = (2, 28)  # git init -b needs 2.28; the commit path keeps MIN_GIT_VERSION (RESEARCH Pitfall 7)
# a tag name the code picks, never typed text (MIG-01); matches git's own tag-name rule closely enough
# for the one constant name this app ever passes (PRE_ATOMIC_TAG)
_TAG_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
# the initial branch name the code passes to init, never typed text (ROOT-06)
_BRANCH_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
# (marker under the git directory, label) in the order they are checked; --git-path finds each one in a linked worktree
_BUSY_MARKERS = (
    ("MERGE_HEAD", "a merge"),
    ("rebase-merge", "a rebase"),
    ("rebase-apply", "a rebase"),
    ("CHERRY_PICK_HEAD", "a cherry-pick"),
    ("REVERT_HEAD", "a revert"),
    ("BISECT_LOG", "a bisect"),
)
_VERSION_RE = re.compile(r"git version (\d+(?:\.\d+)*)")
# the only GIT_* variables handed on from the user's session: the identity inputs git-commit reads.
# The author and committer dates are not identity, and a stale exported date would stamp every commit
# the app makes, so they are stripped like every other GIT_* variable.
_IDENTITY_VARS = (
    "GIT_AUTHOR_NAME",
    "GIT_AUTHOR_EMAIL",
    "GIT_COMMITTER_NAME",
    "GIT_COMMITTER_EMAIL",
)


# These can start programs of the user (hooks, filters, a signing program) that may never end: their time limit always
# ends the whole process tree (22-REVIEW WR-07)
_STARTS_PROGRAMS = frozenset({"commit", "switch", "add", "reset"})


@dataclass(frozen=True)
class GitContext:
    """The git executable to run and, for tests, a stand-in for subprocess.run.

    whole_tree gives every call the time limit that ends the whole process tree; without it only the calls that can
    start programs of the user have it (a Pull asks for it: it must always end).
    strict makes run_git raise GitNoAnswer for a call that did not end in time or could not start, for a caller whose
    questions read a failure as "no" (the state of the Git menu).
    config holds `name=value` settings for every call of this context (the temporary folder of a combine).
    """

    exe: Path
    runner: Callable | None = None
    whole_tree: bool = False
    strict: bool = False
    config: tuple[str, ...] = ()


class GitNoAnswer(Exception):
    """A git call of a strict context gave no answer at all (the time limit, or it could not start)."""


@dataclass(frozen=True)
class GitRun:
    returncode: int
    stdout: str
    stderr: str
    raw: bytes = b""  # the undecoded stdout

    @property
    def output(self) -> str:
        """Stdout and stderr together; hook output arrives on stderr."""
        return "\n".join(part for part in (self.stdout.strip(), self.stderr.strip()) if part)


_GIT_KEY = r"SOFTWARE\GitForWindows"


def _read_git_install_path(hive_name: str) -> str | None:
    """The InstallPath value of Git for Windows in one hive ("HKCU" or "HKLM"), read through the 64-bit view; None when absent."""
    try:
        import winreg

        hive = {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE}[hive_name]
        with winreg.OpenKey(hive, _GIT_KEY, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            value, _kind = winreg.QueryValueEx(key, "InstallPath")
    except (OSError, ImportError, KeyError):
        return None
    return value if isinstance(value, str) and value else None


def installed_git(
    *,
    read_install_path: Callable[[str], str | None] | None = None,
    environ: Mapping[str, str] | None = None,
    exists: Callable[[str], bool] | None = None,
    platform: str | None = None,
) -> str | None:
    """Where Git for Windows is when it is not on PATH, in the installer's order (packaging/detect.nsh, plan 21-07).

    The user's and then the machine's GitForWindows InstallPath (64-bit registry view), then Program Files, then
    the per-user Programs folder; only an existing cmd\\git.exe counts. Other systems look nowhere. Never raises.
    """
    if (sys.platform if platform is None else platform) != "win32":
        return None
    read = _read_git_install_path if read_install_path is None else read_install_path
    env = os.environ if environ is None else environ
    is_file = os.path.isfile if exists is None else exists
    candidates: list[str] = []
    for hive in ("HKCU", "HKLM"):
        try:
            install = read(hive)
        except OSError:
            install = None
        if install:
            candidates.append(os.path.join(install, "cmd", "git.exe"))
    program_files = env.get("ProgramW6432") or env.get("ProgramFiles")
    if program_files:
        candidates.append(os.path.join(program_files, "Git", "cmd", "git.exe"))
    local = env.get("LOCALAPPDATA")
    if local:
        candidates.append(os.path.join(local, "Programs", "Git", "cmd", "git.exe"))
    for candidate in candidates:
        try:
            if is_file(candidate):
                return candidate
        except OSError:
            continue
    return None


def find_git(repo_root: Path, *, which: Callable[[str], str | None] | None = None) -> Path | Issue:
    """Resolve git once: PATH first, then the installer's places; a git found inside the repository is refused, never run."""
    found = (which or shutil.which)("git")  # looked up per call, so a test can replace shutil.which
    if not found and which is None:
        found = installed_git()  # looked up per call, so the conftest guard applies
    if not found:
        return Issue(Severity.WARNING, "git.not_found", "git was not found on PATH")
    path = Path(found).resolve()
    root = Path(repo_root).resolve()
    if path == root or root in path.parents:
        return Issue(
            Severity.WARNING, "git.inside_repo", f"the git found on PATH is inside the repository ({path}); it is not run"
        )
    return path


def _env(environ: Mapping[str, str] | None = None, *, windows: bool | None = None) -> dict[str, str]:
    """The app's environment: the author and committer name and email are kept, every other GIT_* variable is stripped.

    A differently cased identity name is promoted only on Windows, where the environment is case-insensitive;
    elsewhere git ignores it, so it is dropped. An exact upper-case key always wins.
    """
    source = os.environ if environ is None else environ
    fold_case = (sys.platform == "win32") if windows is None else windows
    env = {k: v for k, v in source.items() if not k.upper().startswith("GIT_")}
    # a stray GIT_DIR or GIT_INDEX_FILE would redirect every call, so only the identity comes back
    for name in _IDENTITY_VARS:
        if name in source:
            env[name] = source[name]
        elif fold_case:
            folded = next((k for k in source if k.upper() == name), None)
            if folded is not None:
                env[name] = source[folded]
    env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "GIT_EDITOR": "true", "LC_ALL": "C"})
    return env


def _text(data) -> str:
    if data is None:
        return ""
    return data.decode("utf-8", errors="replace") if isinstance(data, bytes) else str(data)


def _no_answer(ctx: GitContext, code: str, text: str) -> Issue:
    if ctx.strict:
        raise GitNoAnswer(text)
    return Issue(Severity.ERROR, code, text)


def run_git(
    ctx: GitContext,
    repo: Path,
    *args: str,
    stdin_data: bytes | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    literal: bool = True,
) -> GitRun | Issue:
    """Run one git command in repo; any exit code comes back as a GitRun, a timeout or OS error as an Issue
    (a strict context raises GitNoAnswer for those two).

    Pathspecs are literal unless literal is False; check-ignore rejects the literal magic, so it alone
    turns it off (it takes plain paths on stdin).
    Raises ValueError, before anything starts, for a subcommand outside ALLOWED_SUBCOMMANDS.
    """
    if not args or args[0] not in ALLOWED_SUBCOMMANDS:
        raise ValueError(f"git {args[0] if args else ''} is not allowed")
    pathspecs = "--literal-pathspecs" if literal else "--no-literal-pathspecs"
    told = [word for item in ctx.config for word in ("-c", item)]
    argv = [str(ctx.exe), pathspecs, "-c", "core.quotepath=false", *told, "-C", str(repo), *args]
    options = {"input": stdin_data} if stdin_data is not None else {}
    ends_tree = ctx.runner is None and (ctx.whole_tree or args[0] in _STARTS_PROGRAMS)
    started = time.time()
    try:
        if ends_tree:
            done = run_to_end(argv, env=_env(), timeout=timeout, **options)
        else:
            done = run_process(argv, runner=ctx.runner, env=_env(), timeout=timeout, **options)
    except subprocess.TimeoutExpired:
        if ends_tree and args[0] in _STARTS_PROGRAMS:
            drop_own_locks(ctx, repo, started)
        return _no_answer(ctx, "git.timeout", f"git {args[0]} did not finish within {timeout:g} s")
    except OSError as e:
        return _no_answer(ctx, "git.not_run", f"Could not run git: {e.strerror or e}")
    raw =done.stdout if isinstance(done.stdout, bytes) else _text(done.stdout).encode("utf-8")
    return GitRun(done.returncode, _text(done.stdout), _text(done.stderr), raw)


def drop_own_locks(ctx: GitContext, repo: Path, started: float) -> None:
    """Remove the lock files of a git step that the time limit ended: git had no chance to, and they would block repo for good.

    Call it only once the whole process tree has ended. Only the locks of git's list of files that were made after the step
    began (`started`, time.time()) and that do not change any more; on Windows a lock another program works with is open
    and cannot be deleted, so it stays.
    """
    found = run_git(ctx, repo, "rev-parse", "--git-path", "index.lock")
    if not _ok(found) or not found.stdout.strip():
        return
    lock = Path(repo) / found.stdout.strip()  # an absolute answer stays as it is

    def ours() -> dict[Path, int]:
        ages = {}
        for path in (lock, *lock.parent.glob("next-index-*.lock")):
            try:
                age = path.stat()
            except OSError:
                continue
            if age.st_mtime >= started - 2:  # some disks round the time
                ages[path] = age.st_mtime_ns
        return ages

    before = ours()
    if not before:
        return
    time.sleep(0.5)  # a lock of another program, working right now, is gone or newer by then
    after = ours()
    for path, stamp in before.items():
        if after.get(path) == stamp:
            try:
                path.unlink()
            except OSError:
                pass


# -- locks a cut-off git left behind (plan 22-30, 22-REVIEW-2 WR-06) ----------------------------------

LEFT_OVER_AGE = 180.0  # seconds: no step of git holds a lock longer without a git process that tells of it
_SECOND_LOOK = 0.5
FREE = "free"  # no lock
IN_USE = "in use"  # a lock that is young or still changes: another program works, or a step was cut off a moment ago
HELD = "held"  # an old lock that a running program may still own: it is never removed
LEFT_OVER = "left over"  # an old lock nobody owns: git was ended and could not remove it


@dataclass(frozen=True)
class Locks:
    """The lock files of a repository that git would stumble over, and what is known about them."""

    state: str = FREE
    stamps: tuple[tuple[Path, int], ...] = ()


def look_at_locks(ctx: GitContext, repo: Path, *, refs_only: bool = False) -> Locks:
    """Who holds the locks of git's list of files, of HEAD and of the current branch and its tracking branch; reads only.

    A lock is LEFT_OVER only when all of this holds: it is older than LEFT_OVER_AGE, it did not change between two looks,
    Windows opens it for this app alone, and no git of this user that started before the lock was made still runs (git
    closes a lock and keeps it while it waits for a script or an editor). Costs one git process, and half a second only
    when there is a lock.
    """
    names = [] if refs_only else ["index.lock"]
    names += ["HEAD.lock", "ORIG_HEAD.lock", "packed-refs.lock"]
    branch = current_branch(ctx, repo)
    if branch is not None:
        names += [f"refs/heads/{branch}.lock", f"refs/remotes/origin/{branch}.lock"]
    found = run_git(ctx, repo, "rev-parse", *(word for name in names for word in ("--git-path", name)))
    lines = found.stdout.splitlines() if _ok(found) else []
    if len(lines) != len(names):
        return Locks()

    def look() -> dict[Path, int]:
        stamps = {}
        for line in lines:
            path = Path(repo) / line  # an absolute answer stays as it is
            try:
                stamps[path] = path.stat().st_mtime_ns
            except OSError:
                continue
        return stamps

    first = look()
    if not first:
        return Locks()
    time.sleep(_SECOND_LOOK)
    stamps = look()
    if not stamps:
        return Locks()
    listed = tuple(stamps.items())
    if stamps != first or any(time.time() - stamp / 1e9 < LEFT_OVER_AGE for stamp in stamps.values()):
        return Locks(IN_USE, listed)
    free = all(nobody_has_open(path) and not runs_since_before("git.exe", stamp / 1e9) for path, stamp in listed)
    return Locks(LEFT_OVER if free else HELD, listed)


def drop_left_over(locks: Locks) -> bool:
    """Remove the locks look_at_locks called LEFT_OVER; True when none of them is there any more.

    Each is looked at once more directly before: one that changed, or that somebody opened, stays.
    """
    for path, stamp in locks.stamps:
        try:
            if locks.state != LEFT_OVER or path.stat().st_mtime_ns != stamp or not nobody_has_open(path):
                return False
            path.unlink()
        except FileNotFoundError:
            continue
        except OSError:
            return False
    return True


def clear_left_over(ctx: GitContext, repo: Path, *, refs_only: bool = False) -> str:
    """look_at_locks and drop_left_over in one: FREE when nothing is in the way (any more), else IN_USE or HELD."""
    locks = look_at_locks(ctx, repo, refs_only=refs_only)
    if locks.state != LEFT_OVER:
        return locks.state
    return FREE if drop_left_over(locks) else IN_USE


# -- read-only primitives: each returns None (or an Issue) on failure and never raises ---------------


def _ok(run: GitRun | Issue) -> bool:
    return isinstance(run, GitRun) and run.returncode == 0


def git_version(ctx: GitContext) -> tuple[int, ...] | None:
    """The leading numbers of `git --version` ("git version 2.49.0.windows.1" gives (2, 49, 0)); None when unreadable."""
    run = run_git(ctx, Path("."), "--version")
    found = _VERSION_RE.search(run.stdout) if _ok(run) else None
    return tuple(int(part) for part in found.group(1).split(".")) if found else None


def busy_operation(ctx: GitContext, repo: Path) -> str | None:
    """"a merge", "a rebase", "a cherry-pick", "a revert" or "a bisect" when one is in progress in repo, else None.

    Each marker's place comes from `rev-parse --git-path`, so it is found when the git directory
    is private to a linked worktree (.git/worktrees/<wt>/modules/Custom) and not under repo/.git.
    """
    for marker, label in _BUSY_MARKERS:
        run = run_git(ctx, repo, "rev-parse", "--git-path", marker)
        if not _ok(run) or not run.stdout.strip():
            continue
        path = Path(run.stdout.strip())
        if (path if path.is_absolute() else Path(repo) / path).exists():
            return label
    return None


def identity_known(ctx: GitContext, repo: Path) -> bool:
    """True when git knows both the author and the committer (from config or the GIT_AUTHOR_*/GIT_COMMITTER_* variables)."""
    return _ok(run_git(ctx, repo, "var", "GIT_AUTHOR_IDENT")) and _ok(run_git(ctx, repo, "var", "GIT_COMMITTER_IDENT"))


def show_toplevel(ctx: GitContext, path: Path) -> Path | None:
    run = run_git(ctx, path, "rev-parse", "--show-toplevel")
    return Path(run.stdout.strip()) if _ok(run) and run.stdout.strip() else None


def current_branch(ctx: GitContext, repo: Path) -> str | None:
    """The checked-out branch name; None for a detached HEAD (symbolic-ref exits 1)."""
    run = run_git(ctx, repo, "symbolic-ref", "-q", "--short", "HEAD")
    return run.stdout.strip() or None if _ok(run) else None


def head_commit(ctx: GitContext, repo: Path) -> str | None:
    run = run_git(ctx, repo, "rev-parse", "-q", "--verify", "HEAD")
    return run.stdout.strip() or None if _ok(run) else None


def short_hash(ctx: GitContext, repo: Path, rev: str = "HEAD") -> str | None:
    run = run_git(ctx, repo, "rev-parse", "--short", rev)
    return run.stdout.strip() or None if _ok(run) else None


def has_ref(ctx: GitContext, repo: Path, ref: str) -> bool:
    """True when ref names a commit; the exit code decides."""
    return _ok(run_git(ctx, repo, "rev-parse", "-q", "--verify", f"{ref}^{{commit}}"))


def tag_commit(ctx: GitContext, repo: Path, name: str) -> str | None:
    """The full commit hash tag name points at, or None when the tag does not exist."""
    run = run_git(ctx, repo, "rev-parse", "-q", "--verify", f"refs/tags/{name}^{{commit}}")
    return run.stdout.strip() or None if _ok(run) else None


def main_ref(ctx: GitContext, repo: Path) -> str | None:
    """The ref that stands for main: the local branch when it exists, else origin/main, else None."""
    for ref in ("refs/heads/main", "refs/remotes/origin/main"):
        if has_ref(ctx, repo, ref):
            return ref
    return None


def is_ancestor(ctx: GitContext, repo: Path, ancestor: str, descendant: str) -> bool | None:
    """Whether ancestor is reachable from descendant (merge-base exits 0 or 1); None when git cannot tell."""
    run = run_git(ctx, repo, "merge-base", "--is-ancestor", ancestor, descendant)
    if isinstance(run, Issue) or run.returncode not in (0, 1):
        return None
    return run.returncode == 0


def count_commits(ctx: GitContext, repo: Path, revs: str) -> int | None:
    """How many commits `revs` selects (for example "HEAD..main"); None when git cannot count them."""
    run = run_git(ctx, repo, "rev-list", "--count", revs)
    try:
        return int(run.stdout.strip()) if _ok(run) else None
    except ValueError:
        return None


def committed_gitlink(ctx: GitContext, parent: Path, rel: str) -> str | None:
    """The commit the parent's HEAD records for the submodule at rel; None when HEAD has no such entry."""
    run = run_git(ctx, parent, "ls-tree", "-z", "HEAD", "--", rel)
    if not _ok(run):
        return None
    meta = run.stdout.split("\0", 1)[0].partition("\t")[0].split()
    return meta[2] if len(meta) == 3 and meta[1] == "commit" else None


def index_paths(ctx: GitContext, repo: Path) -> frozenset[str] | Issue:
    """Every path git tracks (its list of files, the index), as git spells it.

    The whole list and no path argument: Windows limits a command line to about 32,000 characters, and `ls-files`
    reads no paths from stdin, so a question about several hundred files is answered from this list.
    """
    run = run_git(ctx, repo, "ls-files", "-z")
    if isinstance(run, Issue):
        return run
    if run.returncode != 0:
        return Issue(Severity.ERROR, "git.failed", f"git ls-files failed (git exit {run.returncode})\n{run.output}")
    return frozenset(name for name in run.stdout.split("\0") if name)


def head_paths(ctx: GitContext, repo: Path) -> frozenset[str] | Issue:
    """Every path the last commit holds, as git spells it; empty when the branch has no commit yet."""
    if head_commit(ctx, repo) is None:
        return frozenset()
    run = run_git(ctx, repo, "ls-tree", "-r", "-z", "--name-only", "HEAD")
    if isinstance(run, Issue):
        return run
    if run.returncode != 0:
        return Issue(Severity.ERROR, "git.failed", f"git ls-tree failed (git exit {run.returncode})\n{run.output}")
    return frozenset(name for name in run.stdout.split("\0") if name)


def tracked_paths(ctx: GitContext, repo: Path, rels) -> set[str] | Issue:
    """Which of rels git already tracks; a list of any length."""
    rels = set(rels)
    if not rels:
        return set()
    listed = index_paths(ctx, repo)
    return listed if isinstance(listed, Issue) else rels & listed


def ignored_paths(ctx: GitContext, repo: Path, rels) -> list[str] | Issue:
    """Which of rels (untracked paths) the repo's ignore rules cover; check-ignore exits 0 when some match, 1 when none."""
    rels = list(rels)
    if not rels:
        return []
    # --no-index: rels are untracked, and without it git glob-matches each name against the index first
    run = run_git(ctx, repo, "check-ignore", "--no-index", "-z", "--stdin", stdin_data=_nul_paths(rels), literal=False)
    if isinstance(run, Issue):
        return run
    if run.returncode == 1:
        return []
    if run.returncode != 0:
        return Issue(Severity.ERROR, "git.failed", f"git check-ignore failed (git exit {run.returncode})\n{run.output}")
    return [name for name in run.stdout.split("\0") if name]


def head_blob(ctx: GitContext, repo: Path, rel: str, rev: str = "HEAD") -> bytes | None:
    """What HEAD (or the commit rev) holds for rel, as the work tree would have it (`cat-file --filters`); None when it lacks the path.

    The smudge filter is applied, so a clean file under core.autocrlf=true hashes the same as its CRLF
    work-tree copy, which the raw blob would not.
    """
    run = run_git(ctx, repo, "cat-file", "--filters", f"{rev}:{rel}")
    return run.raw if _ok(run) else None


def stored_blob(ctx: GitContext, repo: Path, rel: str, rev: str = "HEAD") -> bytes | None:
    """What HEAD (or rev) stores for rel, exactly as the repository holds it (no filter); None when it lacks the path."""
    run = run_git(ctx, repo, "cat-file", "blob", f"{rev}:{rel}")
    return run.raw if _ok(run) else None


def committed_forms(ctx: GitContext, repo: Path, rel: str, rev: str = "HEAD") -> Iterator[bytes]:
    """Every form the file of HEAD (or of the commit rev) can have on disk, the likelier first; nothing when it lacks the path.

    A file git left alone is the same in both forms. Under core.autocrlf=true the work tree copy of a clean file
    has CRLF line ends when git checked it out, and the LF line ends the repository stores when the app wrote
    it; git calls both clean. So the first form is what git would check out (`head_blob`), and the second, the
    stored one, is looked up (one more git process) only when the first holds a carriage return and can
    therefore differ: a caller that finds its match in the first form, or stops early, never pays for it.
    Only these byte forms count, never "the same apart from line ends".
    """
    filtered = head_blob(ctx, repo, rel, rev)
    if filtered is None:
        return
    yield filtered
    if b"\r" in filtered:
        stored = stored_blob(ctx, repo, rel, rev)
        if stored is not None and stored != filtered:
            yield stored


def head_matches(ctx: GitContext, repo: Path, rel: str, data: bytes) -> bool:
    """True when data (the bytes of the file on disk) are exactly a form the last commit holds for rel."""
    return any(form == data for form in committed_forms(ctx, repo, rel))


def head_matches_digest(ctx: GitContext, repo: Path, rel: str, digest: str) -> bool:
    """True when digest (SHA-256, hex) is the hash of a form the last commit holds for rel; for a file whose bytes are not at hand."""
    return any(hashlib.sha256(form).hexdigest() == digest for form in committed_forms(ctx, repo, rel))


def head_blob_like(ctx: GitContext, repo: Path, rel: str, current: bytes) -> bytes | None:
    """The form of the committed file that has the line ends of `current`, for a diff that must show real changes only.

    The form equal to current when there is one, else the one that agrees with it on CRLF or LF, else the first.
    None when HEAD lacks the path.
    """
    forms = list(committed_forms(ctx, repo, rel))
    if not forms:
        return None
    crlf = b"\r\n" in current
    same = next((form for form in forms if form == current), None)
    if same is not None:
        return same
    return next((form for form in forms if (b"\r\n" in form) == crlf), forms[0])


def commit_files(ctx: GitContext, repo: Path, rev: str = "HEAD") -> list[str] | None:
    """The paths a commit changed (`diff-tree --root`, NUL-separated and unquoted); None when git cannot list them."""
    run = run_git(ctx, repo, "diff-tree", "--root", "--no-commit-id", "--name-only", "-r", "-z", rev)
    if not _ok(run):
        return None
    return [name for name in run.raw.decode("utf-8", errors="replace").split("\0") if name]


@dataclass(frozen=True)
class LogEntry:
    """One commit of the history: the full id, the commit time (seconds since 1970), author name, subject and the rest of the message.

    parents are the full ids of the commits it follows: none for the first commit, two for a combining one; None when not read.
    """

    sha: str
    time: int
    author: str
    subject: str
    body: str
    parents: tuple[str, ...] | None = None


# the id with the ids of the parents; NUL ends each commit (-z); a unit separator ends each field
_LOG_FORMAT = "--format=%H %P%x1f%ct%x1f%an%x1f%s%x1f%b"
_SHA_RE = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")  # a full SHA-1 or SHA-256 id, as git itself prints it


def commit_log(ctx: GitContext, repo: Path, limit: int = 500) -> tuple[list[LogEntry], bool] | Issue:
    """The newest `limit` commits of HEAD in git's own order (newest first), and whether older ones exist.

    One more than the limit is asked for, so `True` means there are commits beyond the ones returned. A repository
    whose branch has no commit yet gives `([], False)`, never an error. Messages and names are read as UTF-8 (the
    log is asked to re-encode them) with replacement characters for damaged bytes; they are returned as typed.
    """
    if head_commit(ctx, repo) is None:
        if current_branch(ctx, repo) is not None:  # the branch exists and holds nothing yet
            return [], False
        return Issue(Severity.ERROR, "git.failed", "git could not find the current commit of this repository")
    run = run_git(
        ctx, repo, "log", "-n", str(limit + 1), "-z", "--no-color", "--no-show-signature", "--encoding=UTF-8", _LOG_FORMAT
    )
    if isinstance(run, Issue):
        return run
    if run.returncode != 0:
        return Issue(Severity.ERROR, "git.failed", f"git log failed (git exit {run.returncode})\n{run.output}")
    entries = _log_entries(run)
    return entries[:limit], len(entries) > limit


def _log_entries(run: GitRun) -> list[LogEntry]:
    entries = []
    for record in run.raw.decode("utf-8", errors="replace").split("\0"):
        record = record.lstrip("\n")  # a log without -z would put a line break between commits; harmless to drop
        if not record:
            continue
        fields = record.split("\x1f", 4)
        ids = fields[0].split()
        if len(fields) < 5 or not ids or not all(_SHA_RE.fullmatch(found) for found in ids):
            continue  # a field that holds a unit separator of its own: the record is not trusted
        try:
            when = int(fields[1])
        except ValueError:
            when = 0
        entries.append(LogEntry(ids[0], when, fields[2], fields[3], fields[4].rstrip("\n"), tuple(ids[1:])))
    return entries


def commit_entry(ctx: GitContext, repo: Path, sha: str) -> LogEntry | None:
    """One commit by its full id, as commit_log lists it; None when there is no such commit (or sha is no full id)."""
    if not _SHA_RE.fullmatch(sha):
        return None
    run = run_git(
        ctx, repo, "log", "-n", "1", "-z", "--no-color", "--no-show-signature", "--encoding=UTF-8", _LOG_FORMAT, sha, "--"
    )
    entries = _log_entries(run) if _ok(run) else []
    return entries[0] if entries and entries[0].sha == sha else None


_STATUS_WORDS = {"A": "Added", "D": "Removed"}  # every other letter (M, T, ...) reads as Changed


def commit_file_changes(ctx: GitContext, repo: Path, sha: str) -> list[tuple[str, str]] | None:
    """(Added | Changed | Removed, path) for each file a commit changed, in git's path order; None when git cannot list them.

    A merge commit is compared with its first parent only (`diff-tree` prints nothing for a merge by default, and with
    -m it prints the files against every parent, so `log -m --first-parent` does the listing); a first commit lists
    all its files; renames are shown as a removed and an added file. sha must be a full commit id such as commit_log returns.
    """
    if not _SHA_RE.fullmatch(sha):
        return None
    run = run_git(
        ctx, repo, "log", "-n", "1", "-m", "--first-parent", "--name-status", "--no-renames", "-z", "--no-show-signature",
        "--format=", sha, "--",
    )
    if not _ok(run):
        return None
    fields = run.raw.decode("utf-8", errors="replace").split("\0")
    changes = []
    for index in range(0, len(fields) - 1, 2):  # a status letter, then the path
        letter, path = fields[index], fields[index + 1]
        if letter and path:
            changes.append((_STATUS_WORDS.get(letter[0], "Changed"), path))
    return changes


def status_entries(ctx: GitContext, repo: Path) -> list[str] | Issue:
    """The path of every changed or untracked file (`status --porcelain=v1 -z -uall`), each counted once.

    A rename or copy entry is followed by its source path in the next NUL field; it is skipped, so the
    entry counts once under its new path. A file taken out of git's list that is still on disk has two
    entries (`D ` and `??`) and counts once too.
    """
    run = run_git(ctx, repo, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    if isinstance(run, Issue):
        return run
    if run.returncode != 0:
        return Issue(Severity.ERROR, "git.failed", f"git status failed (git exit {run.returncode})\n{run.output}")
    fields = run.stdout.split("\0")
    paths, index = [], 0
    while index < len(fields):
        entry = fields[index]
        index += 1
        if len(entry) < 4:  # the empty field after the last NUL
            continue
        if entry[0] in "RC" or entry[1] in "RC":
            index += 1
        paths.append(entry[3:])
    return list(dict.fromkeys(paths))


@dataclass(frozen=True)
class StatusEntry:
    """One path of `git status`: its two-character code (index, work tree; `??` is untracked) and the path under repo."""

    code: str
    path: str


def status_changes(ctx: GitContext, repo: Path) -> list[StatusEntry] | Issue:
    """Every changed or untracked path with its status code, in git's order (`status --porcelain=v1 -z -uall --no-renames`).

    --no-renames turns a rename into a delete and an add, so the removed name is never hidden behind a
    rename's second field. One git process, whatever the number of files.
    """
    run = run_git(ctx, repo, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames")
    if isinstance(run, Issue):
        return run
    if run.returncode != 0:
        return Issue(Severity.ERROR, "git.failed", f"git status failed (git exit {run.returncode})\n{run.output}")
    entries = []
    for field in run.stdout.split("\0"):
        if len(field) >= 4:  # two code characters, a space and the path; the empty field after the last NUL is skipped
            entries.append(StatusEntry(field[:2], field[3:]))
    return entries


def without_empty_entries(ctx: GitContext, repo: Path, entries: list[StatusEntry]) -> list[StatusEntry]:
    """The entries of status_changes that hold something of the user: an entry of git's list alone is none (22-REVIEW-2 WR-02).

    Left out: a file that was marked for a commit and then deleted (`AD`: neither the last commit nor the folder has it),
    and a file that holds exactly what the last commit holds while only git's list says otherwise: it was taken out of the
    list (`D ` and `??`), a change was marked for a commit and then undone in the folder (`MM`), or only its line ends are
    others than those git noted (` M`; git itself refuses a commit of it). same_as_last_commit says which files these are.
    Commit Changes does not list them, so no other step may ask for a commit of them.
    """
    by_path: dict[str, list[StatusEntry]] = {}
    for entry in entries:
        by_path.setdefault(entry.path.casefold(), []).append(entry)
    empty, asked = set(), {}
    for folded, found in by_path.items():
        if all(entry.code == "AD" for entry in found):
            empty.add(folded)
            continue
        known = next((entry.path for entry in found if "D" in entry.code and "A" not in entry.code), None)
        if found[0].code in (" M", "MM"):
            asked[folded] = found[0].path
        elif known is not None and any(entry.code == "??" for entry in found):
            asked[folded] = known
    same = same_as_last_commit(ctx, repo, list(asked.values()))
    for folded, known in asked.items():
        if folded not in same and by_path[folded][0].code != " M":  # git's list does not name the committed file: its bytes count too
            try:
                if not head_matches(ctx, repo, known, (Path(repo) / known).read_bytes()):
                    continue
            except OSError:
                continue
            same.add(folded)
    empty |= same
    return [entry for entry in entries if entry.path.casefold() not in empty] if empty else entries


def same_as_last_commit(ctx: GitContext, repo: Path, rels: list[str]) -> set[str]:
    """Which of rels (files git lists as changed) a commit would find nothing new in, casefolded: git itself is asked.

    Git notes the length a file had and lists a file of another length as changed without reading it. Its settings
    (core.autocrlf, .gitattributes) can store that file exactly as before: a library a program saved again with other line
    ends, or with both kinds in one file. Such a file is listed, and a commit of it fails. So git is asked for the id it would
    store the file under (`hash-object`, which writes nothing and takes no lock), and only the id of the last commit counts: a
    real edit has another one. A file a filter program works on is never called the same, so that no program starts here;
    nor is a link, or a file whose right to be run changed. Nothing is the same when git gives no answer.
    """
    rels = [rel for rel in rels if not rel.startswith('"') and "\n" not in rel]  # hash-object reads one path from each line
    filters = _filters(ctx, repo, rels) if rels else {}
    if isinstance(filters, Issue):
        return set()
    asked = [rel for rel in rels if filters.get(rel) == "unspecified" and _is_plain_file(Path(repo) / rel)]
    if not asked:
        return set()
    tree = run_git(ctx, repo, "ls-tree", "-r", "-z", "HEAD")
    now = run_git(ctx, repo, "hash-object", "--stdin-paths", stdin_data=b"".join(rel.encode("utf-8") + b"\n" for rel in asked))
    ids = now.stdout.split() if _ok(now) else []
    if not _ok(tree) or len(ids) != len(asked):
        return set()
    known = {}
    for entry in tree.raw.decode("utf-8", errors="replace").split("\0"):
        meta, tab, path = entry.partition("\t")  # `<mode> <type> <id>\t<path>`
        if tab and meta.startswith("100"):
            known[path] = meta.split()
    return {
        rel.casefold() for rel, blob in zip(asked, ids)
        if rel in known and known[rel][2] == blob and _same_right_to_run(Path(repo) / rel, known[rel][0])
    }


def _is_plain_file(path: Path) -> bool:
    return path.is_file() and not path.is_symlink()


def _same_right_to_run(path: Path, mode: str) -> bool:
    return sys.platform == "win32" or os.access(path, os.X_OK) == (mode == "100755")


def drop_empty_entries(ctx: GitContext, repo: Path, rels) -> None:
    """Give the files of rels whose entry holds nothing (without_empty_entries) the one of the last commit; best effort.

    For a step of the app that deletes or changes files another program had marked for a commit. No file is written.
    """
    folded = {rel.casefold() for rel in rels}
    entries = status_changes(ctx, repo)
    if isinstance(entries, Issue):
        return
    entries = [entry for entry in entries if entry.path.casefold() in folded]
    kept = {entry.path for entry in without_empty_entries(ctx, repo, entries)}
    empty = sorted({entry.path for entry in entries} - kept)
    if empty:
        unstage(ctx, repo, empty)


def log_range(ctx: GitContext, repo: Path, old: str, new: str) -> list[tuple[str, str]] | None:
    """(short hash, subject) of the commits in old..new, oldest first; None when git cannot list them."""
    run = run_git(ctx, repo, "log", "--reverse", "--format=%h%x09%s", f"{old}..{new}")
    if not _ok(run):
        return None
    pairs = []
    for line in run.stdout.splitlines():
        short, _, subject = line.partition("\t")
        if short:
            pairs.append((short, subject))
    return pairs


def merge_base(ctx: GitContext, repo: Path, a: str, b: str) -> str | None | Issue:
    """The full id of the newest commit a and b both hold; None when their histories share nothing (Pull's analysis).

    `merge-base` exits 1 with no output for two histories that never met; any other failure is an Issue, so a caller
    never reads "unreadable" as "unrelated". Read-only.
    """
    run = run_git(ctx, repo, "merge-base", a, b)
    if isinstance(run, Issue):
        return run
    found = run.stdout.strip()
    if run.returncode == 1 and not found:
        return None
    if run.returncode != 0 or not _SHA_RE.fullmatch(found):
        return Issue(Severity.ERROR, "git.failed", f"git merge-base failed (git exit {run.returncode})\n{run.output}")
    return found


def ahead_behind(ctx: GitContext, repo: Path, a: str, b: str) -> tuple[int, int] | None:
    """(commits only a has, commits only b has) from `rev-list --left-right --count a...b`; None when git cannot count."""
    run = run_git(ctx, repo, "rev-list", "--left-right", "--count", f"{a}...{b}", "--")
    if not _ok(run):
        return None
    parts = run.stdout.split()
    try:
        return int(parts[0]), int(parts[1])
    except (IndexError, ValueError):
        return None


def changed_between(ctx: GitContext, repo: Path, old: str, new: str) -> list[tuple[str, str]] | Issue:
    """(status letter, path) of every file that differs between the commits old and new, in git's path order.

    One entry per path with no rename detection (a rename is a deleted and an added path), NUL-separated and unquoted
    (`diff-tree -r --no-renames --name-status -z`). The letters are A (added), M (changed), D (deleted) and T (type
    changed). Read-only; Pull's overlap test and its check of the files in the way read this.
    """
    run = run_git(ctx, repo, "diff-tree", "-r", "--no-renames", "--name-status", "-z", old, new, "--")
    if isinstance(run, Issue):
        return run
    if run.returncode != 0:
        return Issue(Severity.ERROR, "git.failed", f"git diff-tree failed (git exit {run.returncode})\n{run.output}")
    fields = run.raw.decode("utf-8", errors="replace").split("\0")
    changes = []
    for index in range(0, len(fields) - 1, 2):  # a status letter, then the path
        letter, path = fields[index], fields[index + 1]
        if letter and path:
            changes.append((letter[0], path))
    return changes


@dataclass(frozen=True)
class FileChange:
    """One path that differs between two commits: its letter (A, M, D, T) and, per side, the file mode and the full blob id.

    A side that has no file there has the mode and the id "".
    """

    letter: str
    path: str
    old_mode: str = ""
    new_mode: str = ""
    old_id: str = ""
    new_id: str = ""


def changed_files(ctx: GitContext, repo: Path, old: str, new: str) -> list[FileChange] | Issue:
    """changed_between with the file mode and the blob id of both sides, so a file on disk can be told to be one or the other."""
    run = run_git(ctx, repo, "diff-tree", "-r", "--no-renames", "--raw", "--no-abbrev", "-z", old, new, "--")
    if isinstance(run, Issue):
        return run
    if run.returncode != 0:
        return Issue(Severity.ERROR, "git.failed", f"git diff-tree failed (git exit {run.returncode})\n{run.output}")
    fields = run.raw.decode("utf-8", errors="replace").split("\0")
    changes = []
    for index in range(0, len(fields) - 1, 2):  # `:<old mode> <new mode> <old id> <new id> <letter>`, then the path
        parts = fields[index].removeprefix(":").split()
        path = fields[index + 1]
        if len(parts) != 5 or not path:
            return Issue(Severity.ERROR, "git.failed", "git diff-tree gave an answer that cannot be read")
        old_mode, new_mode, old_id, new_id, letter = parts
        changes.append(FileChange(
            letter[0], path,
            "" if letter[0] == "A" else old_mode, "" if letter[0] == "D" else new_mode,
            "" if letter[0] == "A" else old_id, "" if letter[0] == "D" else new_id,
        ))
    return changes


_LFS_POINTER = b"version https://git-lfs"  # how every file begins that Git LFS stores in place of the real one
_LFS_POINTER_MAX = 1024


def lfs_files(ctx: GitContext, repo: Path, changes) -> list[str] | Issue:
    """The paths of changes (FileChange) whose content Git LFS keeps elsewhere, sorted; an Issue when git cannot tell.

    Two signs, each enough: the settings of the repository name the LFS filter for the path (`check-attr filter`), or one
    of the two versions is the short text LFS stores in place of the file, which also finds files whose setting arrives
    with the same update.
    """
    changes = list(changes)
    if not changes:
        return []
    filters = _filters(ctx, repo, [change.path for change in changes])
    if isinstance(filters, Issue):
        return filters
    found = {path for path, name in filters.items() if name == "lfs"}
    ids = {
        blob: None for change in changes for blob, mode in ((change.old_id, change.old_mode), (change.new_id, change.new_mode))
        if blob and mode != "160000"
    }
    run = run_git(ctx, repo, "cat-file", "--batch-check=%(objectname) %(objectsize)", "--buffer", stdin_data=_lines(ids))
    if isinstance(run, Issue):
        return run
    small = []
    for line in run.stdout.splitlines():
        blob, _, size = line.partition(" ")
        if size.isdigit() and len(_LFS_POINTER) <= int(size) <= _LFS_POINTER_MAX:
            small.append(blob)
    if run.returncode != 0:
        return Issue(Severity.ERROR, "git.failed", f"git cat-file failed (git exit {run.returncode})\n{run.output}")
    if small:
        run = run_git(ctx, repo, "cat-file", "--batch", "--buffer", stdin_data=_lines(small))
        if isinstance(run, Issue):
            return run
        pointers, rest = set(), run.raw
        while rest:  # `<id> blob <size>\n<content>\n`
            head, _, rest = rest.partition(b"\n")
            parts = head.split()
            if len(parts) != 3 or not parts[2].isdigit():
                break
            size = int(parts[2])
            if rest.startswith(_LFS_POINTER):
                pointers.add(parts[0].decode("ascii", errors="replace"))
            rest = rest[size + 1:]
        found |= {change.path for change in changes if pointers & {change.old_id, change.new_id}}
    return sorted(found, key=str.casefold)


def _filters(ctx: GitContext, repo: Path, rels: list[str]) -> dict[str, str] | Issue:
    """{path: the filter program the settings name for it, "unspecified" for none}, from `check-attr`, which starts none of them."""
    run = run_git(ctx, repo, "check-attr", "-z", "--stdin", "filter", stdin_data=_nul_paths(rels), literal=False)
    if isinstance(run, Issue):
        return run
    if run.returncode != 0:
        return Issue(Severity.ERROR, "git.failed", f"git check-attr failed (git exit {run.returncode})\n{run.output}")
    fields = run.raw.decode("utf-8", errors="replace").split("\0")
    return {fields[index]: fields[index + 2] for index in range(0, len(fields) - 2, 3)}  # the path, `filter`, the value


def _lines(items) -> bytes:
    return b"".join(item.encode("ascii") + b"\n" for item in items)


def index_ids(ctx: GitContext, repo: Path) -> dict[str, str] | Issue:
    """{path: blob id} of git's list of files (`ls-files -s`); a path in conflict has the id ""."""
    run = run_git(ctx, repo, "ls-files", "-s", "-z")
    if isinstance(run, Issue):
        return run
    if run.returncode != 0:
        return Issue(Severity.ERROR, "git.failed", f"git ls-files failed (git exit {run.returncode})\n{run.output}")
    ids: dict[str, str] = {}
    for entry in run.raw.decode("utf-8", errors="replace").split("\0"):
        meta, tab, path = entry.partition("\t")  # `<mode> <id> <stage>\t<path>`
        parts = meta.split()
        if tab and path and len(parts) == 3:
            ids[path] = parts[1] if parts[2] == "0" else ""
    return ids


_DEBUG_ENTRY_RE = re.compile(rb"\d{6} ([0-9a-f]+) 0\t([^\0]*)\0(?:  [^\n]*\n)*?  size: (\d+)\t")


def listed_sizes(ctx: GitContext, repo: Path) -> dict[str, tuple[str, int]]:
    """{path: (blob id, length of the file on disk when git last knew it to be that blob)}, from `ls-files -s --debug`.

    Git takes a file of another length for a change without reading it, so a file that goes back to what git's list holds
    must have this length (it tells Windows from Unix line ends). Empty when git gives no answer in this form.
    """
    run = run_git(ctx, repo, "ls-files", "-s", "--debug", "-z")
    if not _ok(run):
        return {}
    return {
        path.decode("utf-8", errors="replace"): (blob.decode("ascii"), int(size))
        for blob, path, size in _DEBUG_ENTRY_RE.findall(run.raw)
    }


def unmerged_paths(ctx: GitContext, repo: Path) -> list[str] | Issue:
    """The paths git lists as unmerged (a conflict in the index), each once, sorted; empty when the index is clean."""
    run = run_git(ctx, repo, "ls-files", "-u", "-z")
    if isinstance(run, Issue):
        return run
    if run.returncode != 0:
        return Issue(Severity.ERROR, "git.failed", f"git ls-files failed (git exit {run.returncode})\n{run.output}")
    paths = set()
    for entry in run.raw.decode("utf-8", errors="replace").split("\0"):
        _meta, tab, path = entry.partition("\t")  # `<mode> <id> <stage>\t<path>`
        if tab and path:
            paths.add(path)
    return sorted(paths)


def upstream_ahead(ctx: GitContext, repo: Path) -> tuple[str, int] | None:
    """(upstream name, commits HEAD is ahead of it according to the local tracking ref); None without an upstream."""
    name = run_git(ctx, repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if not _ok(name) or not name.stdout.strip():
        return None
    count = run_git(ctx, repo, "rev-list", "--count", "@{u}..HEAD")
    if not _ok(count):
        return None
    try:
        return name.stdout.strip(), int(count.stdout.strip())
    except ValueError:
        return None


# -- writes: only the listed paths, nothing else ----------------------------------------------------


def switch_branch(ctx: GitContext, repo: Path, name: str) -> GitRun | Issue:
    """A plain `git switch name`: local changes come along, and git itself refuses a conflict.

    A success also writes to stderr, so callers use the exit code only. Never forced, merged or discarded.
    """
    return run_git(ctx, repo, "switch", name)


def create_tag(ctx: GitContext, repo: Path, name: str) -> GitRun | Issue:
    """Create a lightweight tag named name at HEAD; raises ValueError before anything starts for an odd name.

    name must be a constant the code chose (MIG-01), never typed text. No message, no -f/--force, never pushed.
    """
    if not _TAG_NAME_RE.fullmatch(name):
        raise ValueError(f"{name!r} is not an allowed tag name")
    return run_git(ctx, repo, "tag", name)


def init_repository(ctx: GitContext, repo: Path, branch: str = "main") -> GitRun | Issue:
    """Initialise an empty repository in the existing folder repo, its first branch named branch.

    Raises ValueError, before anything starts, for a branch outside the plain-name rule. --template=
    keeps a user's init.templateDir hooks out of the new repository (hooks that exist still run at
    commit, D-06). No remote is set and nothing is cloned; the version check (INIT_MIN_VERSION)
    belongs to the caller.
    """
    if not _BRANCH_NAME_RE.fullmatch(branch) or ".." in branch:
        raise ValueError(f"{branch!r} is not an allowed branch name")
    return run_git(ctx, repo, "init", "--template=", "-b", branch)


def _nul_paths(rels) -> bytes:
    return b"".join(rel.encode("utf-8") + b"\0" for rel in rels)


def add_intent(ctx: GitContext, repo: Path, rels) -> GitRun | Issue:
    """Record intent-to-add for new files, so `commit --only` knows them."""
    return run_git(
        ctx, repo, "add", "-N", "--pathspec-from-file=-", "--pathspec-file-nul", stdin_data=_nul_paths(rels)
    )


def unstage(ctx: GitContext, repo: Path, rels) -> GitRun | Issue:
    """Undo an intent-to-add for exactly these paths; the files on disk are untouched."""
    return run_git(
        ctx, repo, "reset", "-q", "--pathspec-from-file=-", "--pathspec-file-nul", stdin_data=_nul_paths(rels)
    )


def _commit_with_message(
    ctx: GitContext, repo: Path, message: str, args: tuple[str, ...], stdin_data: bytes | None, timeout: float
) -> GitRun | Issue:
    """Run `git commit -F <message file> <args>`; the message goes through a temp file outside the repo."""
    try:
        with tempfile.NamedTemporaryFile("wb", suffix=".txt", delete=False) as handle:
            handle.write(message.encode("utf-8"))
            name = handle.name
    except OSError as e:
        return Issue(Severity.ERROR, "git.not_run", f"Could not write the commit message: {e.strerror or e}")
    try:
        return run_git(ctx, repo, "commit", "--only", "-F", name, *args, stdin_data=stdin_data, timeout=timeout)
    finally:
        try:
            os.unlink(name)
        except OSError:
            pass


def commit_paths(
    ctx: GitContext, repo: Path, message: str, rels, *, timeout: float = COMMIT_TIMEOUT
) -> GitRun | Issue:
    """Commit exactly rels from the working tree; other staged or changed files stay as they are."""
    return _commit_with_message(
        ctx, repo, message, ("--pathspec-from-file=-", "--pathspec-file-nul"), _nul_paths(rels), timeout
    )


def commit_gitlink(
    ctx: GitContext, parent: Path, message: str, rel: str, *, timeout: float = COMMIT_TIMEOUT
) -> GitRun | Issue:
    """Commit only the submodule entry at rel in the parent repo."""
    return _commit_with_message(ctx, parent, message, ("--", rel), None, timeout)
