"""The only module that lets Git talk to the user's own remote: Check Remote, Check Address, Push and Pull (Phase 22-14 to 22-16, GIT-03).

Custom is linked to a repository on GitHub (Git > Remote...). This module asks that repository what is waiting, on
request only (D-08: nothing here runs at start, on a timer or when a menu opens) and with Git's own sign-in (D-06): the
user's sign-in helper stays active, the app never asks for, sees, stores or logs a password or an access key, and a
stored address that holds a user name or password is refused before any process starts. Every line Git prints passes
gitaddress.shown before it is kept, so no text of any outcome, step line or output holds a secret.

The policy of what a network Git process may do is the one table POLICY (research A1): https is the only transport,
no password program of another Git tool is started, a repository setting cannot start a program, a stalled
connection ends and Cancel ends the whole process tree this app started (procs). It is deliberately not the catalog's
policy (catalog.gitnet clears the sign-in helper); this module imports nothing of the catalog, and tests/
test_catalog_layering.py keeps the commit path from ever reaching it (NETWORK_MODULES). The local reads (the branch,
the commit counts, the stored remote) go through gitops and gitconfig; only SYNC_SUBCOMMANDS touch the network. A Pull
also changes files of Custom, and for that alone (never the network) it starts the few APPLY_SUBCOMMANDS itself. That part
(commit_aside and move_to) is shared with the undo of a commit (gitundo), which never contacts the remote.
Qt-free; imports only models, procs, collection, gitops, gitaddress, gitconfig, gittexts, pullfiles.
"""

import os
import re
import shutil
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from . import gitaddress, gitconfig, gitops, gittexts, procs, pullfiles
from .collection import FOOTPRINTS_DIR, OWN_DIR, SYMBOLS_DIR
from .gitops import GitContext
from .models import Issue, Severity

# The only Git subcommands this module starts with the network policy; anything else raises before a start.
SYNC_SUBCOMMANDS = frozenset({"ls-remote", "fetch", "push"})
# The only subcommands this module starts in Custom that change something there (never the network). `merge` moves Custom
# forward to one commit, `reset` gives paths of Git's list of files their old entry again (the undo; it never writes a
# file), `update-index` gives single paths the entry of one of the two versions (_take_over: files that are already there),
# `update-ref` keeps the app's note of what the remote's branch holds (refs/remotes/origin/<branch>, never a branch
# of the user), `read-tree` writes the files the update adds before the others (_add_new_files) and `worktree` makes and
# removes the folder outside Custom where a combining commit is made. The exact forms are _check_apply_args; anything else
# raises before a start.
APPLY_SUBCOMMANDS = frozenset({"merge", "reset", "update-index", "update-ref", "read-tree", "worktree"})
# What is started in that folder outside Custom, and never in Custom: Git's own combine undoes a failure with a reset of
# every file (plan 22-28), which would take the saves of the user with it. `update-index` and `commit` make the new commit of
# an undo (plan 22-31).
ASIDE_SUBCOMMANDS = frozenset({"read-tree", "update-index", "checkout-index", "merge", "commit"})
# What is started with a list of files of its own (a temporary file), never with the one of Custom: it writes no file.
OWN_INDEX_SUBCOMMANDS = frozenset({"read-tree", "update-index", "write-tree"})

NET_TIMEOUT = 600.0  # ls-remote and fetch: a sign-in can take long, so no shorter overall limit; the stall guard ends a dead line
APPLY_TIMEOUT = 300.0  # the update of the files, with the user's own scripts (they run as for a commit)
PUSH_TIMEOUT = 1800.0  # a first push of a whole collection can be large (research A3); the stall guard ends a dead line
OUTPUT_LINES = 8  # the Show box of a step window
_REASON_LIMIT = 200

# kind -> (name, value, why). "config" rows are passed as -c name=value on every call, "env" rows are set in the
# environment, "absent" rows name what must never be set (a test proves each is missing from the argv and the environment).
POLICY = (
    ("config", "protocol.allow", "never", "https only: no ext::, file or ssh transport, even if another tool set one"),
    ("config", "protocol.https.allow", "always", "the one transport this module speaks"),
    ("config", "core.askPass", "", "a password program of another Git tool runs even with terminal prompts off"),
    ("config", "core.fsmonitor", "false", "a repository setting must not start a program"),
    ("config", "submodule.recurse", "false", "nothing but Custom is contacted"),
    ("config", "http.lowSpeedLimit", "1000", "a stalled line ends instead of waiting for ever"),
    ("config", "http.lowSpeedTime", "120", "seconds below the limit before Git gives up"),
    ("config", "core.quotepath", "false", "file names come back as they are"),
    ("env", "GIT_TERMINAL_PROMPT", "0", "a console-less Git must never wait for typed input"),
    ("env", "GIT_ASKPASS", "", "the same reason as core.askPass"),
    ("env", "GIT_OPTIONAL_LOCKS", "0", "a read never takes a lock of Custom"),
    ("env", "GIT_LFS_SKIP_SMUDGE", "1", "a pulled .gitattributes cannot route files through another program"),
    ("env", "LC_ALL", "C", "Git's texts are English, so every pattern below matches"),
    ("absent", "credential.helper", "", "the user's own sign-in helper must run (D-06)"),
    ("absent", "GCM_INTERACTIVE", "", "the helper may open its own window; a value the user set is theirs"),
    ("absent", "GIT_CONFIG_GLOBAL", "", "the user's own settings hold their sign-in and name"),
    ("absent", "GIT_CONFIG_NOSYSTEM", "", "the computer's settings hold the sign-in helper"),
)
_NET_CONFIG = tuple(f"{name}={value}" for kind, name, value, _why in POLICY if kind == "config")
# What only a push is told on top of the policy: the user's own settings must not widen what one push sends (T-22-35,
# T-22-36). The command line names the one branch; these three close the settings that could add more or force.
PUSH_POLICY = (
    ("push.followTags", "false", "a setting of the user must not send tags along"),
    ("push.recurseSubmodules", "no", "nothing but Custom is sent"),
    (f"remote.{gitconfig.REMOTE_NAME}.mirror", "false", "a mirror setting would send every branch and delete the others"),
)
_PUSH_CONFIG = tuple(f"{name}={value}" for name, value, _why in PUSH_POLICY)
_NET_ENV = {name: value for kind, name, value, _why in POLICY if kind == "env"}
# What the update of the files is told on top of the user's own settings (T-22-42): no program started by a setting, no
# other repository, file names as they are, and no setting that sets the user's own changes aside and brings them back.
APPLY_POLICY = (
    ("core.fsmonitor", "false", "a repository setting must not start a program"),
    ("submodule.recurse", "false", "nothing but Custom is updated"),
    ("core.quotepath", "false", "file names come back as they are"),
    ("merge.autoStash", "false", "a setting of the user must not set their files aside and bring them back"),
    ("merge.directoryRenames", "false", "a folder renamed on one side must not move the new files of the other side"),
)
_APPLY_CONFIG = tuple(f"{name}={value}" for name, value, _why in APPLY_POLICY)
_APPLY_ENV = {"GIT_LFS_SKIP_SMUDGE": "1"}  # a pulled .gitattributes cannot route files through another program
# the variables of the helper's own tracing: they can print secrets into the output the step window shows
_DROPPED_PREFIXES = ("GCM_TRACE",)

# the kinds of an outcome (SyncOutcome.kind): the good ones first, then every refusal and failure
UP_TO_DATE = "up_to_date"
NEWS = "news"
EMPTY = "empty"
NO_BRANCH = "no_branch"
ADDRESS_EMPTY = "address_empty"
ADDRESS_NOT_EMPTY = "address_not_empty"
_OK_KINDS = frozenset({UP_TO_DATE, NEWS, EMPTY, NO_BRANCH, ADDRESS_EMPTY, ADDRESS_NOT_EMPTY})
PUSHED = "pushed"
NOTHING_TO_PUSH = "nothing_to_push"
_OK_KINDS = _OK_KINDS | {PUSHED, NOTHING_TO_PUSH}
PULLED = "pulled"
NOTHING_TO_PULL = "nothing_to_pull"
_OK_KINDS = _OK_KINDS | {PULLED, NOTHING_TO_PULL}
SAME_FILE = "same_file"  # both sides changed the same file: nothing is written (D-07)
NO_IDENTITY = "no_identity"  # the combining commit needs a Git name and email
UNCOMMITTED = "uncommitted_files"  # files with changes that are not committed lie where the update would write
FILES_IN_USE = "files_in_use"  # another program holds a file the update has to replace
LFS_FILES = "lfs_files"  # the update holds files Git LFS keeps elsewhere: this app cannot download them
UPDATE_FAILED = "update_failed"  # the update did not end well; Custom is as it was before it (nothing written, or undone)
UPDATE_HALFWAY = "update_halfway"  # the update did not end well and the undo could not finish: files are named
UNDONE = "undone"  # gitundo: the undo of a commit is complete
_OK_KINDS = _OK_KINDS | {UNDONE}
PULL_KINDS = frozenset({
    PULLED, NOTHING_TO_PULL, SAME_FILE, NO_IDENTITY, UNCOMMITTED, FILES_IN_USE, LFS_FILES, UPDATE_FAILED, UPDATE_HALFWAY,
})
CANCELLED = "cancelled"
UNRELATED = "unrelated"
NO_REMOTE = "no_remote"
REMOTE_UNREADABLE = "remote_unreadable"
NOT_HTTPS = "not_https"
HAS_SECRET = "has_secret"
TWO_ADDRESSES = "two_addresses"
NOT_ON_A_BRANCH = "not_on_a_branch"
UNFINISHED = "unfinished_step"
NO_HELPER = "no_sign_in_helper"
NO_COMMITS = "no_commits"
GIT_MISSING = "git_missing"
GIT_NOT_STARTED = "git_not_started"
BAD_ADDRESS = "bad_address"

# a branch name Git accepts, and that cannot be read as an option or a refspec
_BRANCH_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._/+#@=,-]*")
_HEAD_LINE_RE = re.compile(r"([0-9a-f]{40}(?:[0-9a-f]{24})?)\trefs/heads/(.+)")
_SHA_RE = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
_REMOTE = gitconfig.REMOTE_NAME


@dataclass(frozen=True)
class SyncGit:
    """The Git executable, whether a local address may be used (tests only), a stand-in for the process starter and one
    for the local reads (a fake never starts a process).

    allow_file is the one test-only permission: it lets the file transport through and skips the https check and the
    sign-in-helper check of preflight, nothing else. No code of the app sets it.
    """

    exe: Path
    allow_file: bool = False
    starter: Callable | None = None
    runner: Callable | None = None

    def local(self) -> GitContext:
        return GitContext(self.exe, self.runner, whole_tree=True)


@dataclass(frozen=True)
class SyncRun:
    """How one Git call ended. lines are the last stderr lines, already without any secret."""

    returncode: int
    stdout: str
    lines: tuple[str, ...] = ()
    cancelled: bool = False
    timed_out: bool = False
    started: bool = True


@dataclass(frozen=True)
class SyncOutcome:
    """What a step found or why it stopped; text is the sentence for the window and the log (without a glyph).

    ahead and behind count the commits on each side (None when the step could not count them), tip is the full id of
    the remote's newest commit ("" when the remote has no such branch), files names files of Custom (a Pull), output is
    at most OUTPUT_LINES lines of what Git said for the Show box, note is the second (amber) line of a Check Address row
    or of a Pull (a file somebody saved meanwhile, an update Git did not end well).
    uncertain is True when a Push ended after its commits began to be sent, so it is not known what the remote holds now:
    the main window then forgets what it knew and asks the user to press Check Remote.
    """

    kind: str
    level: Severity
    text: str
    host: str = ""
    branch: str = ""
    ahead: int | None = None
    behind: int | None = None
    tip: str = ""
    files: tuple[str, ...] = ()
    output: tuple[str, ...] = ()
    note: str = ""
    uncertain: bool = False

    @property
    def ok(self) -> bool:
        """True when the step reached an answer from the remote (a refusal, a failure and a cancel are not)."""
        return self.kind in _OK_KINDS


@dataclass(frozen=True)
class Prepared:
    """What a step needs once every refusal that needs no network has passed (url and host are "" for an undo)."""

    custom: Path
    ctx: GitContext
    url: str
    host: str
    branch: str
    step: str = gittexts.STEP_PULL

    @property
    def texts(self) -> gittexts.MoveTexts:
        return gittexts.UNDO_TEXTS if self.step == gittexts.STEP_UNDO else gittexts.PULL_TEXTS


# -- the argv and the environment ---------------------------------------------------------------------------------------


def _argv(git: SyncGit, sub: str, args, repo: Path | None = None) -> list[str]:
    """The full argv of one call; raises ValueError, before anything starts, for a subcommand outside SYNC_SUBCOMMANDS."""
    if sub not in SYNC_SUBCOMMANDS:
        raise ValueError(f"git {sub} is not allowed here")
    items = list(_NET_CONFIG)
    if git.allow_file:
        items.append("protocol.file.allow=always")
    if sub == "push":
        items.extend(_PUSH_CONFIG)
    argv = [str(git.exe), "--literal-pathspecs"]
    for item in items:
        argv += ["-c", item]
    if repo is not None:
        argv += ["-C", str(repo)]
    return [*argv, sub, *args]


def _env(environ: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment of a network call, built from scratch: the user's own settings stay, the fixed values are set.

    gitops' environment keeps the four identity variables and strips every other GIT_* variable (so no GIT_CONFIG_* and no
    GIT_TRACE*); the tracing variables of the sign-in helper go too. GCM_INTERACTIVE and the helper's other settings are
    the user's own and are never set or removed here.
    """
    env = gitops._env(environ)
    for name in [key for key in env if key.upper().startswith(_DROPPED_PREFIXES)]:
        del env[name]
    env.update(_NET_ENV)
    return env


def _start_process(argv, *, env, capture_stdout):
    """The one place a network process is started (tests replace it; a test without a stand-in must never reach it)."""
    return procs.start_process(argv, env=env, capture_stdout=capture_stdout)


def _clean_lines(lines, limit: int | None = None) -> tuple[str, ...]:
    """The lines without a secret in any address, empty ones dropped; the last `limit` when a limit is given."""
    kept = [gitaddress.shown(line).strip() for line in lines]
    kept = [line for line in kept if line]
    return tuple(kept if limit is None else kept[-limit:])


def _exec(
    git: SyncGit,
    sub: str,
    args,
    *,
    repo: Path | None,
    stop: Callable[[], bool] | None,
    on_line: Callable[[str], None] | None = None,
    timeout: float = NET_TIMEOUT,
) -> SyncRun:
    """Run one network call to its end; any exit code comes back as a SyncRun, a start failure as started=False."""
    argv = _argv(git, sub, args, repo)

    def relay(line: str) -> None:
        if on_line is not None:
            on_line(gitaddress.shown(line))

    try:
        if git.starter is not None:
            done = git.starter(argv, env=_env(), stop=stop, timeout=timeout, on_line=relay, capture_stdout=True)
        else:
            done = _start_process(argv, env=_env(), capture_stdout=True).run(stop=stop, timeout=timeout, on_line=relay)
    except OSError:
        return SyncRun(-1, "", started=False)
    raw = done.stdout
    text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw or "")
    code = -1 if done.returncode is None else int(done.returncode)
    return SyncRun(code, text, _clean_lines(done.lines), bool(done.cancelled), bool(done.timed_out))


def plain_step(line: str) -> str | None:
    """The plain step line for one line of Git's progress (UI-SPEC section 4), or None when it says nothing new."""
    text = line.strip().lower()
    if text.startswith(("receiving objects", "resolving deltas", "remote:", "from ")):
        return "Receiving changes..."
    if text.startswith(("counting objects", "compressing objects", "writing objects", "delta compression", "enumerating objects")):
        return "Sending the new commits..."
    return None


def _stepper(on_step: Callable[[str], None] | None) -> Callable[[str], None]:
    """on_step that never repeats the line it just gave."""
    last = [""]

    def step(text: str) -> None:
        if on_step is not None and text and text != last[0]:
            last[0] = text
            on_step(text)

    return step


def _progress(step: Callable[[str], None]) -> Callable[[str], None]:
    def on_line(line: str) -> None:
        text = plain_step(line)
        if text:
            step(text)

    return on_line


# -- what a failure is, in the fixed order of research A3 ---------------------------------------------------------------

_NOT_REACHABLE = ("could not resolve host:", "failed to connect to", "could not connect to server", "connection timed out",
                  "ssl certificate problem", "network is unreachable", "unable to connect")
_SIGN_IN = ("authentication failed for", "the requested url returned error: 403")
_NOT_FOUND = ("repository not found", "the requested url returned error: 404")
_PRIVATE_EMAIL = ("gh007", "your push would publish a private email address")
_PROTECTED = ("gh006", "protected branch update failed for")
_TOO_LARGE = ("gh001", "exceeds github's file size limit", "this exceeds")


def classify(run) -> str:
    """The failure key (gittexts.NOT_REACHABLE ... OTHER_FAILURE) of one finished call, by the first rule that matches.

    run needs `returncode`, `stdout` (a text) and `lines` (the last stderr lines). The order is research A3's: not
    reachable, a stall, sign-in refused, not found, a push the remote has news for, a push a remote hook refused (private
    email, protected branch, too large file, any other), an address that is not https, another program using Custom, and
    anything else. Push's porcelain lines on stdout and Git's texts on stderr are read, nothing else.
    """
    stderr = "\n".join(run.lines).lower()
    stdout_lines = [line for line in str(run.stdout).splitlines() if line.strip()]
    if any(word in stderr for word in _NOT_REACHABLE):
        return gittexts.NOT_REACHABLE
    if "operation too slow" in stderr:
        return gittexts.STALLED
    if ("could not read username for" in stderr and "terminal prompts disabled" in stderr) or any(
        word in stderr for word in _SIGN_IN
    ):
        return gittexts.SIGN_IN
    if ("repository '" in stderr and "' not found" in stderr) or any(word in stderr for word in _NOT_FOUND):
        return gittexts.NOT_FOUND
    for line in stdout_lines:
        flag, _, rest = line.partition("\t")
        if flag == "!" and "[rejected]" in rest and ("(fetch first)" in rest or "(non-fast-forward)" in rest):
            return gittexts.REJECTED_NEWS
    if any("[remote rejected]" in line for line in stdout_lines) or "remote rejected" in stderr:
        if any(word in stderr for word in _PRIVATE_EMAIL):
            return gittexts.PRIVATE_EMAIL
        if any(word in stderr for word in _PROTECTED):
            return gittexts.PROTECTED_BRANCH
        if any(word in stderr for word in _TOO_LARGE):
            return gittexts.TOO_LARGE
        return gittexts.REJECTED_OTHER
    if "transport '" in stderr and "' not allowed" in stderr:
        return gittexts.UNSUPPORTED
    if "unable to create '" in stderr and "index.lock" in stderr and "file exists" in stderr:
        return gittexts.IN_USE
    return gittexts.OTHER_FAILURE


def _failure(run: SyncRun, step: str, host: str, *, cancelled_text: str) -> SyncOutcome | None:
    """The outcome of a call that did not end well, or None when it did (exit code 0 and not stopped)."""
    if run.cancelled:
        return SyncOutcome(CANCELLED, Severity.INFO, cancelled_text, host)
    if not run.started:
        return SyncOutcome(GIT_NOT_STARTED, Severity.ERROR, gittexts.GIT_NOT_STARTED, host)
    if run.timed_out:
        return SyncOutcome(gittexts.TIMED_OUT, Severity.ERROR, gittexts.network_failure(gittexts.TIMED_OUT, step, host), host,
                           output=run.lines[-OUTPUT_LINES:])
    if run.returncode == 0:
        return None
    key = classify(run)
    level = Severity.WARNING if (key == gittexts.SIGN_IN and step == gittexts.STEP_ADDRESS) else Severity.ERROR
    return SyncOutcome(key, level, gittexts.network_failure(key, step, host), host, output=run.lines[-OUTPUT_LINES:])


def _refuse(kind: str, text: str, host: str = "", branch: str = "") -> SyncOutcome:
    return SyncOutcome(kind, Severity.ERROR, text, host, branch)


# -- the refusals that need no network (shared by Check Remote, Push and Pull) ------------------------------------------


def _resolve_git(root: Path, git: SyncGit | None) -> SyncGit | SyncOutcome:
    if git is not None:
        return git
    found = gitops.find_git(Path(root))
    if isinstance(found, Issue):
        return _refuse(GIT_MISSING, gittexts.GIT_NOT_FOUND)
    return SyncGit(Path(found))


def sync_git_for(root: Path, *, find_git: Callable = gitops.find_git) -> SyncGit | SyncOutcome:
    """The SyncGit for a collection root (Git found as everywhere else), or the refusal when Git is missing."""
    found = find_git(Path(root))
    if isinstance(found, Issue):
        return _refuse(GIT_MISSING, gittexts.GIT_NOT_FOUND)
    return SyncGit(Path(found))


def preflight(root: Path, git: SyncGit, *, step: str = gittexts.STEP_CHECK) -> Prepared | SyncOutcome:
    """Everything that can be refused without a network process, in the contract's order (UI-SPEC section 4b).

    No remote, an unreadable remote, an address that is not https, an address that holds a user name or password (the
    form check's own pointer, never the address), a second address for sending, Custom not on a branch, an unfinished
    Git step, no sign-in helper and no commit yet. Nothing here starts a network process: the stored address is
    checked again by gitaddress.check_address, so nothing Git could print or pass on is ever started with it (T-22-62,
    T-22-56). Check Remote, Push and Pull call this; `step` is only the word the sentences end with.
    """
    custom = Path(root) / OWN_DIR
    ctx = git.local()
    remote = gitconfig.read_remote(ctx, custom)
    if isinstance(remote, Issue):
        reason = gitaddress.shown(remote.text)[:_REASON_LIMIT]
        return _refuse(REMOTE_UNREADABLE, gittexts.REMOTE_UNREADABLE.format(reason=reason))
    if remote is None:
        return _refuse(NO_REMOTE, gittexts.NO_REMOTE)
    checked = gitaddress.check_address(remote.url)
    url = remote.url
    host = gitaddress.host_of(remote.url)
    if isinstance(checked, str):
        looks_https = remote.url.strip().lower().startswith("https://")
        if git.allow_file and not looks_https:
            host = host or "the remote"  # a local address of a test: no host to show
        elif checked == gitaddress.HAS_SECRET:
            return _refuse(HAS_SECRET, gittexts.REMOTE_HAS_SECRET)
        else:
            return _refuse(NOT_HTTPS, gittexts.REMOTE_NOT_HTTPS)
    else:
        url, host = checked.url, checked.host
    if remote.push_url or remote.more_urls:
        return _refuse(TWO_ADDRESSES, gittexts.REMOTE_TWO_ADDRESSES, host)
    branch = gitops.current_branch(ctx, custom)
    if branch is None or not _BRANCH_RE.fullmatch(branch) or ".." in branch or branch.endswith(("/", ".lock")):
        return _refuse(NOT_ON_A_BRANCH, gittexts.NOT_ON_A_BRANCH_SYNC, host)
    if gitops.busy_operation(ctx, custom) is not None:
        return _refuse(UNFINISHED, gittexts.UNFINISHED_STEP, host, branch)
    if not git.allow_file and not gitconfig.sign_in_helper(ctx, custom, url):
        return _refuse(NO_HELPER, gittexts.no_sign_in_helper(host), host, branch)
    if gitops.head_commit(ctx, custom) is None:
        return _refuse(NO_COMMITS, gittexts.NO_COMMITS, host, branch)
    return Prepared(custom, ctx, url, host, branch, step)


# -- Check Remote ----------------------------------------------------------------------------------------------------------


def parse_heads(stdout: str) -> dict[str, str]:
    """{branch: full commit id} from the lines of `ls-remote --heads`; a line that is not one is ignored."""
    heads: dict[str, str] = {}
    for line in stdout.splitlines():
        found = _HEAD_LINE_RE.fullmatch(line.rstrip("\r"))
        if found:
            heads[found.group(2)] = found.group(1)
    return heads


def _other(host: str, step: str, run: SyncRun | None = None) -> SyncOutcome:
    lines = run.lines[-OUTPUT_LINES:] if run is not None else ()
    return SyncOutcome(gittexts.OTHER_FAILURE, Severity.ERROR, gittexts.network_failure(gittexts.OTHER_FAILURE, step, host), host,
                       output=lines)


def _counts(ctx: GitContext, custom: Path, sha: str) -> tuple[int, int] | None:
    """(commits only Custom has, commits only the remote has) for HEAD against sha; None when Git cannot count."""
    run = gitops.run_git(ctx, custom, "rev-list", "--left-right", "--count", f"HEAD...{sha}", "--")
    if not isinstance(run, gitops.GitRun) or run.returncode != 0:
        return None
    parts = run.stdout.split()
    try:
        return int(parts[0]), int(parts[1])
    except (IndexError, ValueError):
        return None


def _fetch_tip(
    git: SyncGit, prepared: Prepared, tip: str, stop, step, step_name: str, cancelled: str, on_line=None
) -> SyncOutcome | None:
    """Make sure Custom holds the remote's newest commit `tip` (a fetch of the one branch); None when it does.

    The fetch only adds objects and moves the tracking branch: no file, index or branch of Custom changes. Returns the
    outcome of a failure, a Cancel or a commit that did not arrive.
    """
    host, branch, ctx, custom = prepared.host, prepared.branch, prepared.ctx, prepared.custom
    if gitops.has_ref(ctx, custom, tip):
        _note_tracking(git, prepared, tip)
        return None
    step("Receiving changes...")
    gitops.clear_left_over(ctx, custom, refs_only=True)  # a lock of the tracking branch would stop the fetch for good
    refspec = f"+refs/heads/{branch}:refs/remotes/{_REMOTE}/{branch}"
    fetched = _exec(
        git, "fetch", ["--no-tags", "--no-recurse-submodules", "--progress", "--", _REMOTE, refspec],
        repo=custom, stop=stop, on_line=_progress(step),
    )
    failed = _failure(fetched, step_name, host, cancelled_text=cancelled)
    if failed is not None:
        return failed
    if not gitops.has_ref(ctx, custom, tip):
        return _other(host, step_name, fetched)
    return None


def check_remote(
    root: Path,
    *,
    git: SyncGit | None = None,
    stop: Callable[[], bool] | None = None,
    on_step: Callable[[str], None] | None = None,
) -> SyncOutcome:
    """Ask the remote of Custom what is waiting on each side (D-08: only called by a press on Check Remote).

    `ls-remote --heads` first; a fetch of the one branch into its tracking branch only when the remote's newest commit is
    not known here yet; then the counts. The working files, the index and the branch of Custom are never touched. stop()
    ends the process tree this call started; on_step gets the plain step lines of UI-SPEC section 4.
    """
    resolved = _resolve_git(root, git)
    if isinstance(resolved, SyncOutcome):
        return resolved
    git = resolved
    prepared = preflight(root, git, step=gittexts.STEP_CHECK)
    if isinstance(prepared, SyncOutcome):
        return prepared
    host, branch, ctx, custom = prepared.host, prepared.branch, prepared.ctx, prepared.custom
    step = _stepper(on_step)
    step(f"Contacting {host}...")
    cancelled = gittexts.CHECK_CANCELLED
    listed = _exec(git, "ls-remote", ["--heads", "--", _REMOTE], repo=custom, stop=stop, on_line=_progress(step))
    failed = _failure(listed, gittexts.STEP_CHECK, host, cancelled_text=cancelled)
    if failed is not None:
        return failed
    heads = parse_heads(listed.stdout)
    tip = heads.get(branch, "")
    if not tip:
        _note_tracking(git, prepared, "")
        total = gitops.count_commits(ctx, custom, "HEAD")
        if total is None:
            return _other(host, gittexts.STEP_CHECK)
        if not heads:
            return SyncOutcome(EMPTY, Severity.INFO, gittexts.check_empty(host, total), host, branch, total, 0)
        return SyncOutcome(NO_BRANCH, Severity.INFO, gittexts.check_no_branch(host, branch, total), host, branch, total, 0)
    if not _SHA_RE.fullmatch(tip):
        return _other(host, gittexts.STEP_CHECK)
    failed = _fetch_tip(git, prepared, tip, stop, step, gittexts.STEP_CHECK, cancelled)
    if failed is not None:
        return failed
    if stop is not None and stop():
        return SyncOutcome(CANCELLED, Severity.INFO, cancelled, host)
    base = gitops.run_git(ctx, custom, "merge-base", "HEAD", tip)
    if not isinstance(base, gitops.GitRun) or base.returncode not in (0, 1):
        return _other(host, gittexts.STEP_CHECK)
    if base.returncode == 1:  # no history in common: the repository was not made from Custom; nothing is joined or written
        return SyncOutcome(UNRELATED, Severity.ERROR, gittexts.not_made_from_custom(host), host, branch)
    found = _counts(ctx, custom, tip)
    if found is None:
        return _other(host, gittexts.STEP_CHECK)
    ahead, behind = found
    if not ahead and not behind:
        return SyncOutcome(UP_TO_DATE, Severity.INFO, gittexts.check_up_to_date(host), host, branch, 0, 0, tip)
    return SyncOutcome(NEWS, Severity.INFO, gittexts.check_news(host, ahead, behind), host, branch, ahead, behind, tip)


# -- Push (plan 22-15, GIT-03) -------------------------------------------------------------------------------------------

# The lines of Git's own progress that say the commits are being (or were) sent: from here on nothing certain is known
# about what the remote holds if the connection ends or Cancel is pressed (the pack is built before, nothing is sent)
_SENDING = ("writing objects", "total ")
# progress and address lines that carry nothing the user can act on: they stay out of the Show box
_NOISE = ("enumerating objects", "counting objects", "compressing objects", "writing objects", "delta compression",
          "total ", "to ", "done")
# a refusal after which the remote's branch is certainly as it was: the remote answered for this branch
_ANSWERED = frozenset({gittexts.REJECTED_NEWS, gittexts.REJECTED_OTHER, gittexts.PRIVATE_EMAIL, gittexts.PROTECTED_BRANCH,
                       gittexts.TOO_LARGE, gittexts.UNSUPPORTED, gittexts.IN_USE})
_SHORT_SHA_RE = re.compile(r"[0-9a-f]{4,64}")


def _commits_to_send(ctx: GitContext, custom: Path, commit: str) -> int | None:
    """How many commits up to `commit` no remote-tracking branch of the remote holds (from what is known here; no network)."""
    run = gitops.run_git(ctx, custom, "rev-list", "--count", commit, "--not", f"--remotes={_REMOTE}")
    if not isinstance(run, gitops.GitRun) or run.returncode != 0:
        return None
    try:
        return int(run.stdout.strip())
    except ValueError:
        return None


def _branch_linked(ctx: GitContext, custom: Path, branch: str) -> bool:
    """True when the branch already follows the same branch of the remote (so the push needs no -u)."""

    def read(key: str) -> str:
        run = gitconfig.run_config(ctx, custom, "config", "--get", key)
        return run.stdout.strip() if isinstance(run, gitops.GitRun) and run.returncode == 0 else ""

    return read(f"branch.{branch}.remote") == _REMOTE and read(f"branch.{branch}.merge") == f"refs/heads/{branch}"


def _ref_status(stdout: str, branch: str) -> tuple[str, str] | None:
    """(flag, reason) of the status line of the remote's branch from `push --porcelain`, or None when Git printed none (research A3).

    A line is `<flag>\\t<from>:<to>\\t<summary>`: flag " " a fast-forward (summary old..new), "*" a new branch, "=" up to date,
    "!" refused (summary `[rejected] (fetch first)` ...). The result is read from these lines, never from Git's prose.
    """
    ref = f":refs/heads/{branch}"  # one branch is pushed, so one line names it
    for raw in stdout.splitlines():
        line = raw.rstrip("\r")
        if len(line) < 2 or line[1] != "\t":
            continue
        _flag, _, rest = line.partition("\t")
        summary, _, reason = rest.partition("\t")
        if summary.endswith(ref):
            return line[0], reason
    return None


def _show_lines(run: SyncRun) -> tuple[str, ...]:
    """What Git said that the user can read in the Show box: the refused status lines, then the host's own lines."""
    lines = []
    for raw in run.stdout.splitlines():
        line = raw.rstrip("\r")
        if len(line) > 1 and line[0] == "!" and line[1] == "\t":
            lines.append(line[2:].replace("\t", "  "))
    lines += [line for line in run.lines if not line.lower().startswith(_NOISE)]
    return _clean_lines(lines, OUTPUT_LINES)


def push(
    root: Path,
    *,
    git: SyncGit | None = None,
    stop: Callable[[], bool] | None = None,
    on_step: Callable[[str], None] | None = None,
    on_count: Callable[[int], None] | None = None,
) -> SyncOutcome:
    """Send the commits of the current branch of Custom to the branch of the same name on the remote (D-06, D-08).

    Only called by a press on Git > Push. The newest commit of the branch is written down first, and the one push is
    `<that commit>:refs/heads/<branch>` with machine-readable output: all the missing commits of that one branch in one
    step, or nothing, and a commit another program makes meanwhile is neither sent nor counted as sent. No option that
    forces, deletes or adds tags exists here (the exact argument list is pinned by a test) and the user's own settings
    that could widen it are switched off (PUSH_POLICY). A remote that has news is never overwritten: the push is refused
    and the answer says to pull first. After the first push the branch is linked to the remote's, so later counts are
    known. on_count gets the number of commits about to be sent (counted here, without the network). After a Cancel or a
    lost connection the outcome says only what is certain (uncertain=True when the commits had begun to be sent).
    """
    resolved = _resolve_git(root, git)
    if isinstance(resolved, SyncOutcome):
        return resolved
    git = resolved
    prepared = preflight(root, git, step=gittexts.STEP_PUSH)
    if isinstance(prepared, SyncOutcome):
        return prepared
    host, branch, ctx, custom = prepared.host, prepared.branch, prepared.ctx, prepared.custom
    step = _stepper(on_step)
    tip = gitops.run_git(ctx, custom, "rev-parse", "-q", "--verify", f"refs/heads/{branch}^{{commit}}")
    if not _good(tip) or not _full_id(tip.stdout.strip()):
        return _other(host, gittexts.STEP_PUSH)
    commit = tip.stdout.strip()
    expected = _commits_to_send(ctx, custom, commit)
    if expected and on_count is not None:  # 0 says only that nothing is known here: the remote may have been made anew
        on_count(expected)
    if stop is not None and stop():
        return SyncOutcome(CANCELLED, Severity.INFO, gittexts.PUSH_CANCELLED, host, branch)
    args = ["--porcelain", "--progress", _REMOTE, f"{commit}:refs/heads/{branch}"]
    step(gittexts.contacting(host))
    sending = [False]
    progress = _progress(step)

    def watch(line: str) -> None:
        if line.strip().lower().startswith(_SENDING):
            sending[0] = True
        progress(line)

    run = _exec(git, "push", args, repo=custom, stop=stop, on_line=watch, timeout=PUSH_TIMEOUT)
    return _push_result(root, git, prepared, run, commit, expected, sending[0], stop, on_step)


def _pushed_count(ctx: GitContext, custom: Path, reason: str, expected: int | None) -> int | None:
    """The number of commits a fast-forward sent: counted between the two ids Git printed when it knows the old one."""
    old, _, new = reason.strip().partition("..")
    new = new.lstrip(".")
    if _SHORT_SHA_RE.fullmatch(old) and _SHORT_SHA_RE.fullmatch(new) and gitops.has_ref(ctx, custom, old):
        counted = gitops.count_commits(ctx, custom, f"{old}..{new}")
        if counted is not None:
            return counted
    return expected


def _push_result(
    root: Path,
    git: SyncGit,
    prepared: Prepared,
    run: SyncRun,
    commit: str,
    expected: int | None,
    sending: bool,
    stop: Callable[[], bool] | None,
    on_step: Callable[[str], None] | None,
) -> SyncOutcome:
    """The outcome of the finished push call: the status line first (it is the truth), then what failed and what is certain."""
    host, branch, ctx, custom = prepared.host, prepared.branch, prepared.ctx, prepared.custom
    status = _ref_status(run.stdout, branch)
    flag = status[0] if status is not None else ""
    if status is not None and flag in (" ", "*", "="):  # Git said so itself, even when Cancel was pressed a moment later
        _note_tracking(git, prepared, commit)  # the remote's branch is this commit now
        if not _branch_linked(ctx, custom, branch):
            gitconfig.link_branch(ctx, custom, branch)
        # nothing to pull; what another program committed while the push ran is still to be sent
        since = gitops.count_commits(ctx, custom, f"{commit}..HEAD")
        kept = (since, 0 if since is not None else None, commit)
        if flag == "=":
            return SyncOutcome(NOTHING_TO_PUSH, Severity.INFO, gittexts.nothing_to_push(host), host, branch, *kept)
        # a branch that was not there before got every commit of it, whatever was noted about the remote (WR-06)
        count = gitops.count_commits(ctx, custom, commit) if flag == "*" else _pushed_count(ctx, custom, status[1], expected)
        return SyncOutcome(PUSHED, Severity.SUCCESS, gittexts.pushed(host, branch, count), host, branch, *kept)
    if not run.started:
        return SyncOutcome(GIT_NOT_STARTED, Severity.ERROR, gittexts.GIT_NOT_STARTED, host, branch)
    output = _show_lines(run)
    if run.cancelled:
        if sending:
            return SyncOutcome(CANCELLED, Severity.WARNING, gittexts.push_cancelled_unknown(host), host, branch,
                               output=output, uncertain=True)
        return SyncOutcome(CANCELLED, Severity.INFO, gittexts.PUSH_CANCELLED, host, branch)
    if run.timed_out:
        key = gittexts.TIMED_OUT
    elif run.returncode == 0:
        key = gittexts.OTHER_FAILURE  # Git ended fine but printed no status for the branch: nothing can be claimed
    else:
        key = classify(run)
        if key == gittexts.OTHER_FAILURE and flag == "!":
            key = gittexts.REJECTED_OTHER  # the remote answered for this branch with a refusal of its own
    if sending and key not in _ANSWERED:
        return SyncOutcome(key, Severity.ERROR, gittexts.push_unknown(host), host, branch, output=output, uncertain=True)
    text = gittexts.network_failure(key, gittexts.STEP_PUSH, host, branch)
    if key != gittexts.REJECTED_NEWS:
        return SyncOutcome(key, Severity.ERROR, text, host, branch, output=output)
    # the remote has commits Custom does not: ask what it has (the sign-in is done) so the menu can say Pull first
    learned = check_remote(root, git=git, stop=stop, on_step=on_step)
    if learned.kind == UNRELATED:
        return learned
    if learned.ok and learned.ahead is not None and learned.behind:
        return SyncOutcome(key, Severity.ERROR, text, host, branch, learned.ahead, learned.behind, learned.tip, output=output)
    return SyncOutcome(key, Severity.ERROR, text, host, branch, output=output)


# -- Pull (plans 22-16, 22-17 and 22-28, D-07, GIT-03) ----------------------------------------------------------------------

_PATHS_FROM_STDIN = ["--pathspec-from-file=-", "--pathspec-file-nul"]
_ENTRIES_FROM_STDIN = ["-z", "--index-info"]  # `<mode> <id>\t<path>`, NUL-separated
_MESSAGE_FROM_STDIN = ["-F", "-"]
_TRACKING_PREFIX = f"refs/remotes/{_REMOTE}/"
_UNLINK_RE = re.compile(r"unable to unlink old '(.+?)'")
# Git checked the files first and wrote nothing: what it says then (its texts are English, LC_ALL=C)
_REFUSED = ("would be overwritten by", "would be removed by", "would lose untracked files")
_NOT_WRITTEN = ("unable to write", "unable to create file", "no space left", "write error")
_ASIDE_PREFIX = "kicad-library-manager-pull-"  # the app's own temporary folders
_ASIDE_MAX_AGE = 24 * 3600.0  # seconds: a combine that began longer ago does not run any more
_COMBINE_SCRIPTS = ("pre-merge-commit", "prepare-commit-msg", "commit-msg")
_COMMIT_SCRIPTS = ("pre-commit", "prepare-commit-msg", "commit-msg")


def _full_id(text) -> bool:
    return isinstance(text, str) and _SHA_RE.fullmatch(text) is not None


def _tracking_ref(text) -> bool:
    name = text.removeprefix(_TRACKING_PREFIX) if isinstance(text, str) else ""
    return bool(name) and name != text and _BRANCH_RE.fullmatch(name) is not None and ".." not in name


def _check_apply_args(sub: str, args, paths) -> None:
    """Raise ValueError, before anything starts, unless sub and args are one of the forms started in Custom (and nothing else).

    merge: the move forward to one full id, which never overwrites a file the ignore rules hide. reset: one full id and a
    non-empty list of paths from stdin (never a hard or a merge reset, never without paths). update-index: single entries from
    stdin, which writes no file. update-ref: the remote's
    tracking branch only, set to a full id or removed. read-tree: from one full id to another, with Git's own check that no
    file is overwritten. worktree: the folder of a combine, made without any file at one
    full id, and removed.
    """
    args = list(args)
    ok = False
    if sub == "merge":
        ok = len(args) == 3 and args[:2] == ["--ff-only", "--no-overwrite-ignore"] and _full_id(args[2])
    elif sub == "reset":
        ok = len(args) == 4 and args[0] == "-q" and _full_id(args[1]) and args[2:] == _PATHS_FROM_STDIN and bool(paths)
    elif sub == "update-index":
        ok = args == _ENTRIES_FROM_STDIN and bool(paths)
    elif sub == "update-ref":
        ok = (len(args) == 2 and _tracking_ref(args[0]) and _full_id(args[1])) or (
            len(args) == 2 and args[0] == "-d" and _tracking_ref(args[1])
        )
    elif sub == "read-tree":
        ok = len(args) == 4 and args[:2] == ["-m", "-u"] and _full_id(args[2]) and _full_id(args[3])
    elif sub == "worktree":
        ok = (
            len(args) == 5 and args[:3] == ["add", "--detach", "--no-checkout"] and os.path.isabs(args[3]) and _full_id(args[4])
        ) or (len(args) == 3 and args[:2] == ["remove", "--force"] and os.path.isabs(args[2]))
    if not ok:
        raise ValueError(f"git {sub} {' '.join(args)} is not a form a pull uses")


def _check_aside_args(sub: str, args, data: bytes | None = None) -> None:
    """The same for the folder outside Custom where a commit is made: the one that combines both sides, or an undo.

    commit: what that folder's own list of files holds, with the message from stdin; no form that changes an existing commit
    or passes over a script of the user.
    """
    args = list(args)
    ok = False
    if sub == "read-tree":
        ok = len(args) == 1 and _full_id(args[0])
    elif sub == "checkout-index":
        ok = args == ["--all", "--quiet"]
    elif sub == "merge":
        ok = (
            len(args) == 7 and args[:5] == ["--no-ff", "--no-edit", "-X", "no-renames", "-m"] and bool(args[5])
            and not args[5].startswith("-") and _full_id(args[6])
        )
    elif sub == "update-index":
        ok = args == _ENTRIES_FROM_STDIN and bool(data)
    elif sub == "commit":
        ok = args == _MESSAGE_FROM_STDIN and bool(data)
    if not ok or (data is not None and sub not in ("update-index", "commit")):
        raise ValueError(f"git {sub} {' '.join(args)} is not a form used there")


def _local_argv(git: SyncGit, sub: str, args, repo: Path, config=()) -> list[str]:
    argv = [str(git.exe), "--literal-pathspecs"]
    for item in (*_APPLY_CONFIG, *config):
        argv += ["-c", item]
    return [*argv, "-C", str(repo), sub, *args]


def _apply_argv(git: SyncGit, sub: str, args, repo: Path) -> list[str]:
    """The argv of one local call that changes something in Custom; raises ValueError, before anything starts, outside the forms."""
    if sub not in APPLY_SUBCOMMANDS:
        raise ValueError(f"git {sub} is not allowed here")
    _check_apply_args(sub, args, True)
    return _local_argv(git, sub, args, repo)


def _apply(git: SyncGit, sub: str, args, *, repo: Path, timeout: float | None = None, paths=()) -> gitops.GitRun | Issue:
    """Run one APPLY_SUBCOMMANDS call to its end; any exit code comes back as a GitRun, a timeout or OS error as an Issue.

    Local only (no network policy, no sign-in) and never cancellable: the user's own scripts run as for a commit. paths
    (reset; the entries of update-index) go to Git on stdin, NUL-separated and literal. The time limit ends the whole process
    tree, and this returns only when the tree has ended (WR-07).
    """
    if sub in APPLY_SUBCOMMANDS:
        _check_apply_args(sub, args, paths)  # a reset without paths raises too
    data = b"".join(path.encode("utf-8") + b"\0" for path in paths) or None
    return _run_local(git, _apply_argv(git, sub, args, repo), sub, timeout, data)


def _run_local(
    git: SyncGit, argv, sub: str, timeout: float | None, data: bytes | None = None, stop=None, more_env=None
) -> gitops.GitRun | Issue:
    timeout = APPLY_TIMEOUT if timeout is None else timeout
    env = gitops._env()
    env.update(_APPLY_ENV)
    env.update(more_env or {})
    options = {"input": data} if data is not None else {}
    try:
        if git.runner is not None:
            done = procs.run_process(argv, runner=git.runner, env=env, timeout=timeout, **options)
        else:
            done = procs.run_to_end(argv, env=env, timeout=timeout, stop=stop, **options)
    except procs.Stopped:
        return Issue(Severity.INFO, "git.stopped", f"git {sub} was stopped")
    except procs.ProcessError:  # a timeout (subprocess.TimeoutExpired is one)
        return Issue(Severity.ERROR, "git.timeout", f"git {sub} did not finish within {timeout:g} s")
    except OSError as e:
        return Issue(Severity.ERROR, "git.not_run", f"Could not run git: {e.strerror or e}")
    raw = done.stdout if isinstance(done.stdout, bytes) else gitops._text(done.stdout).encode("utf-8")
    return gitops.GitRun(done.returncode, gitops._text(done.stdout), gitops._text(done.stderr), raw)


def _good(run) -> bool:
    return isinstance(run, gitops.GitRun) and run.returncode == 0


def _note_tracking(git: SyncGit, prepared: Prepared, tip: str) -> None:
    """Make the tracking branch say what the remote just said its branch holds: `tip`, or no branch there ("").

    Git moves it only with a fetch or a push, so after the address was changed or set again it would be missing or tell
    of another repository, and every count made without the network would be wrong (WR-06). Best effort: a failure only
    leaves the old note.
    """
    ref = _TRACKING_PREFIX + prepared.branch
    known = gitops.run_git(prepared.ctx, prepared.custom, "rev-parse", "-q", "--verify", ref)
    noted = known.stdout.strip() if _good(known) else ""
    if noted == tip:
        return
    _apply(git, "update-ref", [ref, tip] if tip else ["-d", ref], repo=prepared.custom)


_ancestors = pullfiles.ancestors


def _path_of(item) -> str:
    return item if isinstance(item, str) else item[1]


def overlap(ours, theirs) -> list[str]:
    """The files both sides changed, as one name each (D-07: two versions of one file are never mixed).

    ours and theirs are the paths each side changed since the commit they share, either plain paths or the (letter, path)
    pairs gitops.changed_between gives. A rename is a deleted and an added path, so both names count; a deletion against a
    change is one path. The rules are stricter than Git's: two paths that differ only by letter case are one file (so are
    they on Windows), and a file against a folder of that name counts in both directions. Sorted, each file once.
    """
    mine: dict[str, str] = {}
    other: dict[str, str] = {}
    for item in ours:
        path = _path_of(item)
        mine.setdefault(path.casefold(), path)
    for item in theirs:
        path = _path_of(item)
        other.setdefault(path.casefold(), path)
    found: dict[str, str] = {}
    for folded, path in mine.items():
        if folded in other:
            found.setdefault(folded, path)
        for folder in _ancestors(folded):  # a folder of ours where the other side has a file of that name
            if folder in other:
                found.setdefault(folder, other[folder])
    for folded, path in other.items():
        for folder in _ancestors(folded):  # a folder of theirs where we have a file of that name
            if folder in mine:
                found.setdefault(folder, mine[folder])
    return sorted(found.values(), key=str.casefold)


def _not_the_same_on_both(mine, theirs) -> tuple[list, list]:
    """Both lists (gitops.FileChange) without the files both sides changed to the same content and mode, or both deleted.

    Nothing is mixed there: Custom already holds what the remote brings, for example because files of an update that was cut
    off were committed (22-REVIEW-2 CR-01).
    """

    def result(change):
        return change.path, change.new_mode, change.new_id

    same = {result(change) for change in mine} & {result(change) for change in theirs}
    return tuple([change for change in side if result(change) not in same] for side in (mine, theirs))


def uncommitted_in_the_way(custom: Path, status, changes, free=frozenset()) -> list[str]:
    """The paths of Custom the update would overwrite or that stand where it writes, with work that is not committed.

    `status` is gitops.status_changes (every changed, staged, deleted or untracked path, whatever its code) and `changes`
    is gitops.changed_between from Custom's commit to the remote's: the paths the update writes or deletes. A path counts
    when it is one of them, lies inside a folder the update replaces by a file, or is a file where the update wants a
    folder, always compared without regard to letter case (two paths that differ only by case are one file on Windows).
    A path the update adds that exists on the disk although Git does not list it (a file the ignore rules hide) counts
    too. What the same update deletes never stands in its own way: a file that only gets another letter case, a file that
    becomes a folder and a folder whose files all go and that becomes a file (WR-04). Nor do the paths in `free`
    (casefolded): what is there is the update's own (pullfiles.UpdateFiles.arrived). Sorted, each path once.
    """
    touched = {path.casefold() for _letter, path in changes}
    folders = {folder for path in touched for folder in _ancestors(path)}
    deleted = {path.casefold(): path for letter, path in changes if letter == "D"}
    found: dict[str, str] = {}
    for entry in status:
        folded = entry.path.casefold()
        if folded in free:
            continue
        if folded in touched or folded in folders or any(folder in touched for folder in _ancestors(folded)):
            found.setdefault(folded, entry.path)
    for letter, path in changes:
        folded = path.casefold()
        if letter != "A" or folded in free or folded in found or any(folder in found for folder in _ancestors(folded)):
            continue  # already named, or named through the file that stands where its folder should be
        for name in _stands_in_the_way(custom, path, deleted):
            found.setdefault(name.casefold(), name)
    return sorted(found.values(), key=str.casefold)


def _stands_in_the_way(custom: Path, path: str, deleted: Mapping[str, str]) -> list[str]:
    """What is on the disk where the update adds `path` and does not go with the same update (deleted: folded path -> path)."""
    blocked = [folder for folder in _ancestors(path) if (custom / folder).is_file() and folder.casefold() not in deleted]
    if blocked:
        return blocked
    target = custom / path
    if not os.path.lexists(target):
        return []
    twin = deleted.get(path.casefold())
    if twin is not None:
        try:
            if os.path.samefile(target, custom / twin):
                return []  # the same file under its old spelling
        except OSError:
            pass
    if target.is_dir() and not target.is_symlink():
        inside = [(Path(folder) / name).relative_to(custom).as_posix() for folder, _dirs, names in os.walk(target) for name in names]
        return [name for name in inside if name.casefold() not in deleted]
    return [path]


def staged_paths(status) -> list[str]:
    """The paths with a change marked for the next commit (the first status column), sorted; none for an untracked file."""
    return sorted({entry.path for entry in status if entry.code[:1] not in (" ", "?", "!")}, key=str.casefold)


def locked_files(custom: Path, changes) -> list[str]:
    """The files the update replaces or deletes that another program holds open so they cannot be written (checked first).

    Each existing file is opened for writing and closed again, which changes nothing in it. A file with the read-only
    attribute is left out: Git replaces those itself. Sorted.
    """
    locked = []
    for letter, path in changes:
        if letter not in ("M", "D", "T"):
            continue
        target = custom / path
        if not target.is_file() or not os.access(target, os.W_OK):
            continue
        try:
            with open(target, "r+b"):
                pass
        except OSError:
            locked.append(path)
    return sorted(locked, key=str.casefold)


def pull(
    root: Path,
    *,
    git: SyncGit | None = None,
    stop: Callable[[], bool] | None = None,
    on_step: Callable[[str], None] | None = None,
    on_apply: Callable[[], None] | None = None,
) -> SyncOutcome:
    """Bring the commits of the remote's branch into Custom when that is clean (D-07, D-08).

    Only called by a press on Git > Pull. The remote's newest commit is fetched (a Cancel works until here), then
    everything is decided from local reads before a file is written: Custom and the remote must share history, a file
    both sides changed refuses the update (nothing is mixed), files Git LFS keeps elsewhere refuse it, a combining commit
    needs a Git name and email and no file marked for a commit, files with changes that are not committed must not lie
    where the update writes, no file the update replaces may be held open by another program, and no unfinished Git step
    may be in Custom. When both sides changed different files, the one commit that combines them is made in a folder
    outside Custom (_combine). Then Custom moves forward to exactly one commit, the remote's or the combining one, so one
    kind of write serves both. on_apply is told right before that: from there on Cancel is off. A finished update is never
    taken back; one that stopped halfway is undone file by file, and no file somebody saved meanwhile is touched
    (pullfiles, _after_update).
    """
    resolved = _resolve_git(root, git)
    if isinstance(resolved, SyncOutcome):
        return resolved
    git = resolved
    prepared = preflight(root, git, step=gittexts.STEP_PULL)
    if isinstance(prepared, SyncOutcome):
        return prepared
    host, branch, ctx, custom = prepared.host, prepared.branch, prepared.ctx, prepared.custom
    step = _stepper(on_step)
    step(gittexts.contacting(host))
    cancelled = gittexts.PULL_CANCELLED
    listed = _exec(git, "ls-remote", ["--heads", "--", _REMOTE], repo=custom, stop=stop, on_line=_progress(step))
    failed = _failure(listed, gittexts.STEP_PULL, host, cancelled_text=cancelled)
    if failed is not None:
        return failed
    tip = parse_heads(listed.stdout).get(branch, "")
    if not tip:  # an empty remote, or one without this branch: there is nothing to bring
        _note_tracking(git, prepared, "")
        total = gitops.count_commits(ctx, custom, "HEAD")
        if total is None:
            return _other(host, gittexts.STEP_PULL)
        return SyncOutcome(NOTHING_TO_PULL, Severity.INFO, gittexts.nothing_to_pull(host), host, branch, total, 0)
    if not _SHA_RE.fullmatch(tip):
        return _other(host, gittexts.STEP_PULL)
    failed = _fetch_tip(git, prepared, tip, stop, step, gittexts.STEP_PULL, cancelled)
    if failed is not None:
        return failed
    if stop is not None and stop():
        return SyncOutcome(CANCELLED, Severity.INFO, cancelled, host, branch)
    base = gitops.merge_base(ctx, custom, "HEAD", tip)
    if isinstance(base, Issue):
        return _other(host, gittexts.STEP_PULL)
    if base is None:  # no history in common: the repository was not made from Custom; nothing is joined or written
        return SyncOutcome(UNRELATED, Severity.ERROR, gittexts.not_made_from_custom(host), host, branch)
    found = gitops.ahead_behind(ctx, custom, "HEAD", tip)
    if found is None:
        return _other(host, gittexts.STEP_PULL)
    ahead, behind = found
    if not behind:
        return SyncOutcome(NOTHING_TO_PULL, Severity.INFO, gittexts.nothing_to_pull(host), host, branch, ahead, 0, tip)
    return _update(git, prepared, tip, base, ahead, behind, stop, step, on_apply)


@dataclass(frozen=True)
class _Record:
    """What is written down before the first write, so the result is judged against it and never against HEAD."""

    before: str  # the full id of the commit Custom is on
    target: str  # the commit Custom moves forward to: the remote's, or the one that combines both sides
    branch: str
    changes: tuple  # gitops.FileChange of every path the update writes or deletes
    files: pullfiles.UpdateFiles

    @property
    def pairs(self) -> list[tuple[str, str]]:
        return pairs(self.changes)


@dataclass(frozen=True)
class Moved:
    """A complete move forward: the commit Custom is on now, the files it changed, and a second line when there is one to say."""

    head: str
    files: tuple[str, ...]
    output: tuple[str, ...] = ()
    note: str = ""


def pairs(changes) -> list[tuple[str, str]]:
    return [(change.letter, change.path) for change in changes]


def _update(
    git: SyncGit,
    prepared: Prepared,
    tip: str,
    base: str,
    ahead: int,
    behind: int,
    stop: Callable[[], bool] | None,
    step: Callable[[str], None],
    on_apply: Callable[[], None] | None,
) -> SyncOutcome:
    """The remote has news: decide, from local reads only, whether the update is clean and safe; then write it."""
    host, branch, ctx, custom = prepared.host, prepared.branch, prepared.ctx, prepared.custom
    changes = gitops.changed_files(ctx, custom, base, tip)  # what the update writes (nothing of ours is touched)
    status = gitops.status_changes(ctx, custom)
    before = gitops.head_commit(ctx, custom)
    if isinstance(changes, Issue) or isinstance(status, Issue) or before is None:
        return _other(host, gittexts.STEP_PULL)
    kept = (ahead, behind, tip)  # the counts every answer from here on carries
    if ahead:
        mine = gitops.changed_files(ctx, custom, base, before)
        if isinstance(mine, Issue):
            return _other(host, gittexts.STEP_PULL)
        mine, changes = _not_the_same_on_both(mine, changes)
        same = overlap(pairs(mine), pairs(changes))
        if same:  # both sides changed the same file: nothing is written, no library file ever holds two versions
            return SyncOutcome(SAME_FILE, Severity.ERROR, gittexts.pull_same_file(host, same), host, branch, *kept,
                               files=tuple(same))
    elsewhere = gitops.lfs_files(ctx, custom, changes)
    if isinstance(elsewhere, Issue):
        return _other(host, gittexts.STEP_PULL)
    if elsewhere:  # Git would write a short text in place of each of these files (WR-05)
        return SyncOutcome(LFS_FILES, Severity.ERROR, gittexts.pull_lfs(elsewhere), host, branch, *kept, files=tuple(elsewhere))
    if ahead and not gitops.identity_known(ctx, custom):  # the combining commit needs a name and email
        return SyncOutcome(NO_IDENTITY, Severity.ERROR, gittexts.PULL_NO_IDENTITY, host, branch, *kept)
    theirs = pairs(changes)
    locks = gitops.look_at_locks(ctx, custom)
    if locks.state in (gitops.IN_USE, gitops.HELD):
        return locked(prepared, kept, locks.state)
    cut_off = locks.state == gitops.LEFT_OVER  # Git was ended here: what it had begun to write is told by content
    undo = pullfiles.cut_off_undo(ctx, custom, locks) if cut_off else None
    if undo is not None:  # it was the undo of a commit, whose files this update need not know (plan 22-31)
        left = undo.put_back()
        status = gitops.status_changes(ctx, custom)
        if left or isinstance(status, Issue):
            return _in_use(prepared, kept, left) if left else _other(host, gittexts.STEP_PULL)
    arrived = pullfiles.UpdateFiles(ctx, custom, before, tip, changes).arrived(status, cut_off=cut_off)
    in_the_way = uncommitted_in_the_way(custom, status, theirs, arrived.free)
    if in_the_way:
        return uncommitted(prepared, kept, in_the_way, status)
    if ahead:
        waiting = [  # the combining commit must not stand between a file marked for a commit and its commit
            path for path in staged_paths(gitops.without_empty_entries(ctx, custom, status)) if path.casefold() not in arrived.free
        ]
        if waiting:
            return SyncOutcome(UNCOMMITTED, Severity.ERROR, gittexts.pull_waiting_for_a_commit(waiting), host, branch,
                               *kept, files=tuple(waiting))
    held = locked_files(custom, theirs)
    if held:
        return _in_use(prepared, kept, held)
    if gitops.busy_operation(ctx, custom) is not None:
        return _refuse(UNFINISHED, gittexts.UNFINISHED_STEP, host, branch)
    if stop is not None and stop():
        return SyncOutcome(CANCELLED, Severity.INFO, gittexts.PULL_CANCELLED, host, branch)
    target = tip
    if ahead:
        step(gittexts.PULL_COMBINING)
        made = _combine(git, prepared, before, tip, stop)
        if isinstance(made, Issue) and made.code == "git.stopped" or (stop is not None and stop()):
            return SyncOutcome(CANCELLED, Severity.INFO, gittexts.PULL_CANCELLED, host, branch)
        if not isinstance(made, str):  # a script of the user said no, or Git could not: Custom was not touched at all
            return SyncOutcome(UPDATE_FAILED, Severity.ERROR, gittexts.PULL_FAILED_UNCHANGED, host, branch, *kept,
                               output=output_lines(made))
        target = made
        changes = gitops.changed_files(ctx, custom, before, target)
        if isinstance(changes, Issue):
            return _other(host, gittexts.STEP_PULL)

    def begin() -> None:
        step(gittexts.PULL_UPDATING)
        if on_apply is not None:
            on_apply()  # Cancel ends here: the files are written now

    moved = move_to(git, prepared, before, target, changes, locks, kept=kept, begin=begin)
    return _pulled(prepared, tip, moved, ahead, behind) if isinstance(moved, Moved) else moved


def move_to(
    git: SyncGit, prepared: Prepared, before: str, target: str, changes, locks: gitops.Locks, *, kept=(), begin=None
) -> Moved | SyncOutcome:
    """Move Custom forward from the commit `before` to its successor `target` (changes: gitops.changed_files of the two).

    The one write of a Pull and of the undo of a commit; the caller has made its checks (look_at_locks gave locks). begin is
    told right before the first write. No file somebody saved meanwhile is touched, a move that stopped halfway is put back
    file by file, and one that was cut off is finished or put right by the next step (pullfiles). Moved, or why not, in the
    words of prepared.texts; kept goes into that answer (the counts of a Pull).
    Git removes a folder with its last file. Symbols and Footprints come back empty: without them the app takes the folder for
    no collection at the next start, and the parts in its history could not be reached (22-REVIEW-3 WR-07).
    """
    ctx, custom = prepared.ctx, prepared.custom
    record = _Record(before, target, prepared.branch, tuple(changes), pullfiles.UpdateFiles(ctx, custom, before, target, changes))
    folders = [custom / name for name in (SYMBOLS_DIR, FOOTPRINTS_DIR) if (custom / name).is_dir()]
    if begin is not None:
        begin()
    refused = _take_over(git, prepared, record, kept, locks)
    if refused is not None:
        return refused
    started = time.time()
    placed, run = _add_new_files(git, prepared, record)
    if run is None:
        run = _apply(git, "merge", ["--ff-only", "--no-overwrite-ignore", target], repo=custom)
    if _was_ended(run):
        gitops.drop_own_locks(ctx, custom, started)
    moved = _after_update(git, prepared, record, run, kept, placed)
    if isinstance(moved, Moved):
        for folder in folders:
            try:
                folder.mkdir(exist_ok=True)
            except OSError:
                pass  # the new commit has a file of that name
    return moved


# -- the files the update adds, written first (plan 22-28) ------------------------------------------------------------------


def _add_new_files(git: SyncGit, prepared: Prepared, rec: _Record) -> "tuple[frozenset[str], gitops.GitRun | Issue | None]":
    """Write the files the update adds before it touches a file that exists; (their paths, None), or how that failed.

    Git checks all files first and then writes them in the order of their names, so a library (Symbols/...) is replaced last,
    after every new model: with a large update a save of it in those seconds would be overwritten. The new files replace
    nothing, so they go first, in a step of their own: Custom's files and Git's list move from the recorded commit to a tree
    that has the added files too. The move forward then finds them as they should be, checks the files it replaces anew and
    replaces them at once. Nothing is done when the update only adds files or only changes some. A file the ignore rules hide
    and a file whose name is taken by one the update deletes are left to the move forward.
    """
    ctx, custom = prepared.ctx, prepared.custom
    gone = {path.casefold() for letter, path in rec.pairs if letter == "D"}
    above = {folder for path in gone for folder in _ancestors(path)}
    added = [
        change for change in rec.changes
        if change.letter == "A" and change.path.casefold() not in gone | above
        and not gone & {folder.casefold() for folder in _ancestors(change.path)}
    ]
    if not added or all(change.letter == "A" for change in rec.changes):
        return frozenset(), None
    if any(change.letter != "A" and change.path.rpartition("/")[2] == ".gitattributes" for change in rec.changes):
        return frozenset(), None  # the new files must be written under the new rules for line ends (22-REVIEW-2 WR-04)
    hidden = gitops.ignored_paths(ctx, custom, [change.path for change in added])
    if isinstance(hidden, Issue):
        return frozenset(), None  # the move forward writes everything, as it can
    added = [change for change in added if change.path not in set(hidden)]
    tree = _tree_with(git, prepared, rec.before, added) if added else None
    if tree is None:
        return frozenset(), None
    run = _apply(git, "read-tree", ["-m", "-u", rec.before, tree], repo=custom)
    return frozenset(change.path for change in added), None if _good(run) else run


def _tree_with(git: SyncGit, prepared: Prepared, before: str, added) -> str | None:
    """The id of the tree of `before` with the added files of the update; made with a list of files of its own. None: not made."""
    try:
        holder = tempfile.mkdtemp(prefix=_ASIDE_PREFIX)
    except OSError:
        return None
    index = Path(holder) / "index"
    entries = b"".join(f"{change.new_mode} {change.new_id}\t{change.path}".encode("utf-8") + b"\0" for change in added)
    try:
        for sub, args, data in (("read-tree", [before], None), ("update-index", ["-z", "--index-info"], entries)):
            if not _good(_own_index(git, sub, args, prepared.custom, index, data)):
                return None
        made = _own_index(git, "write-tree", [], prepared.custom, index)
        return made.stdout.strip() if _good(made) and _full_id(made.stdout.strip()) else None
    finally:
        shutil.rmtree(holder, ignore_errors=True)


def _own_index(git: SyncGit, sub: str, args, custom: Path, index: Path, data: bytes | None = None) -> gitops.GitRun | Issue:
    """Run one OWN_INDEX_SUBCOMMANDS call with `index` as Git's list of files; raises ValueError for any other form or place."""
    args = list(args)
    ok = {
        "read-tree": len(args) == 1 and _full_id(args[0]),
        "update-index": args == ["-z", "--index-info"] and bool(data),
        "write-tree": args == [],
    }
    if sub not in OWN_INDEX_SUBCOMMANDS or not ok[sub] or Path(custom) in Path(index).parents:
        raise ValueError(f"git {sub} {' '.join(args)} is not allowed here")
    return _run_local(git, _local_argv(git, sub, args, custom), sub, None, data, more_env={"GIT_INDEX_FILE": str(index)})


def uncommitted(prepared: Prepared, kept, names, status=None) -> SyncOutcome:
    """Files in the way. Those Git does not list (status) are named only when no other is: a commit cannot take them."""
    listed = None if status is None else {entry.path.casefold() for entry in status}
    known = [name for name in names if listed is None or name.casefold() in listed]
    text = prepared.texts.uncommitted(known) if known else prepared.texts.hidden(names)
    return SyncOutcome(UNCOMMITTED, Severity.ERROR, text, prepared.host, prepared.branch, *kept, files=tuple(known or names))


def _in_use(prepared: Prepared, kept, names) -> SyncOutcome:
    return SyncOutcome(FILES_IN_USE, Severity.ERROR, prepared.texts.in_use(names), prepared.host, prepared.branch, *kept,
                       files=tuple(names))


def locked(prepared: Prepared, kept, state: str) -> SyncOutcome:
    """Custom is locked and the lock stays: another program works in it, or an earlier step was cut off and cannot be cleared."""
    text = gittexts.network_failure(gittexts.IN_USE, prepared.step, prepared.host)
    if state == gitops.HELD:
        text = gittexts.lock_left_behind("Nothing was changed.")
    return SyncOutcome(UPDATE_FAILED, Severity.ERROR, text, prepared.host, prepared.branch, *kept)


def _take_over(git: SyncGit, prepared: Prepared, rec: _Record, kept, locks: gitops.Locks) -> SyncOutcome | None:
    """Directly before the write: look at Custom a last time, and make what an earlier try left there fit. None: go on.

    The checks before took a moment (and a combine can run scripts of the user), so somebody may have saved a file or
    moved Custom since. From here on Git's own check stands: it refuses a file that changed after this look.

    Three small steps follow when an earlier Pull was cut off (22-REVIEW-2 CR-01, WR-01, WR-06), and the app can be ended
    after each of them too. First the files that step left unfinished or missing get their old version again: the lock is
    still there, so the next Pull sees the same and does the same. Then the lock goes: every file holds one whole version
    now, which the next Pull tells by its content. Then Git's list gets the entries of the files that are already there:
    the next Pull finds them listed as they should be.
    """
    ctx, custom = prepared.ctx, prepared.custom
    if gitops.current_branch(ctx, custom) != rec.branch or gitops.head_commit(ctx, custom) != rec.before:
        return locked(prepared, (), gitops.IN_USE)
    status = gitops.status_changes(ctx, custom)
    if isinstance(status, Issue):
        return _other(prepared.host, prepared.step)
    arrived = rec.files.arrived(status, cut_off=locks.state == gitops.LEFT_OVER)
    in_the_way = uncommitted_in_the_way(custom, status, rec.pairs, arrived.free)
    if in_the_way:
        return uncommitted(prepared, kept, in_the_way, status)
    if arrived.redo:
        back = rec.files.redo(arrived.redo)
        if back.kept:
            return uncommitted(prepared, kept, back.kept)
        if back.left:
            return _in_use(prepared, kept, back.left)
    if not gitops.drop_left_over(locks):
        return locked(prepared, kept, gitops.IN_USE)
    rec.files.taken = arrived.taken
    if arrived.entries:
        entries = [f"{mode} {blob}\t{path}" for mode, blob, path in arrived.entries]
        run = _apply(git, "update-index", _ENTRIES_FROM_STDIN, repo=custom, paths=entries)
        if not _good(run):
            return SyncOutcome(UPDATE_FAILED, Severity.ERROR, prepared.texts.failed, prepared.host, prepared.branch, *kept,
                               output=output_lines(run))
    return None


def parents(ctx: GitContext, repo: Path, commit: str) -> list[str] | None:
    run = gitops.run_git(ctx, repo, "rev-list", "--parents", "-n", "1", commit)
    if not _good(run):
        return None
    parts = run.stdout.split()
    return parts[1:] if parts and parts[0] == commit else None


# -- the commit that combines both sides, made outside Custom (plan 22-28) --------------------------------------------------


def _combine(git: SyncGit, prepared: Prepared, before: str, tip: str, stop) -> "str | gitops.GitRun | Issue":
    """Make the commit that combines `before` and `tip` without touching a file of Custom; its full id, or how it failed.

    `git merge` in Custom would be one call, but when it cannot finish (a file is held open, a file was saved meanwhile) Git
    takes every tracked file back to the last commit and then brings back the changes it had noted at the start. What was
    saved in between is gone, also in files the update has nothing to do with. So the merge runs in a folder of its own,
    joined to the same repository (`worktree add`), on no branch: the user's scripts for a commit run there as always and can
    still refuse, and a failure leaves nothing behind. The folder holds only the files the merge writes; all files are put
    there only when the user has a script that could look at them. Cancel works until the commit is made.

    Every call in that folder is told two things on its command line, so no setting of the user changes. Git trusts the
    folder: it belongs to a repository Git already let the app use, and where that is only so through safe.directory (a
    network share) the new folder is not listed there (WR-03). And the scripts are those of Custom, also when the user keeps
    them in a folder inside Custom that is not committed, so none that refuses a commit is passed over (IN-01). A post-merge
    script of the user runs twice, here and after the move forward: Git has no switch for that one script, and a copy of the
    scripts folder without it would break scripts that call each other.
    """
    message = gittexts.COMBINE_MESSAGE.format(host=prepared.host)
    last = ("merge", ["--no-ff", "--no-edit", "-X", "no-renames", "-m", message, tip], None)
    return commit_aside(git, prepared, before, [before, tip], (), last, scripts=_COMBINE_SCRIPTS, stop=stop)


def commit_undo(git: SyncGit, prepared: Prepared, before: str, changes, message: str) -> "str | gitops.GitRun | Issue":
    """Make the new commit of an undo in such a folder: `before` with the new entries of exactly the files of `changes`."""
    entries = []
    for change in sorted(changes, key=lambda change: change.letter != "D"):  # first what goes: a file can become a folder
        mode, blob = (change.new_mode, change.new_id) if change.letter != "D" else ("0", "0" * len(before))
        entries.append(f"{mode} {blob}\t{change.path}".encode("utf-8") + b"\0")
    first = ("update-index", _ENTRIES_FROM_STDIN, b"".join(entries))
    last = ("commit", _MESSAGE_FROM_STDIN, message.encode("utf-8"))
    return commit_aside(git, prepared, before, [before], (first,), last, scripts=_COMMIT_SCRIPTS)


def commit_aside(
    git: SyncGit, prepared: Prepared, before: str, wanted: list[str], first, last, *, scripts, stop=None
) -> "str | gitops.GitRun | Issue":
    """Make one commit in a folder of its own (see _combine); its full id, or how it failed.

    first and last are calls (subcommand, arguments, input): first prepares that folder's list of files, last makes the
    commit. A commit with other parents than `wanted` is no answer. scripts names the user's scripts that call would start.
    """
    ctx, custom = prepared.ctx, prepared.custom
    _drop_old_asides(ctx, custom)
    try:
        holder = Path(tempfile.mkdtemp(prefix=_ASIDE_PREFIX)).resolve()
    except OSError as e:
        return Issue(Severity.ERROR, "git.not_run", f"Could not make a temporary folder: {e.strerror or e}")
    folder = holder / OWN_DIR
    place = _scripts_folder(ctx, custom)
    told = [f"safe.directory={folder.as_posix()}"] + ([f"core.hooksPath={place.as_posix()}"] if place is not None else [])
    ctx = replace(ctx, config=tuple(told))
    try:
        run = _apply(git, "worktree", ["add", "--detach", "--no-checkout", str(folder), before], repo=custom)
        if not _good(run):
            return run
        calls = [("read-tree", [before], None), *first]
        if _has_scripts(prepared.ctx, custom, place, scripts):
            calls.append(("checkout-index", ["--all", "--quiet"], None))
        for sub, args, data in calls:
            run = _aside(git, sub, args, folder=folder, custom=custom, stop=stop, config=told, data=data)
            if not _good(run):
                return run
        sub, args, data = last
        run = _aside(git, sub, args, folder=folder, custom=custom, stop=stop, config=told, data=data)
        if isinstance(run, Issue) and run.code == "git.stopped":
            return run
        made = gitops.head_commit(ctx, folder)  # judged from what is there, not from the exit code
        return made if made is not None and parents(ctx, folder, made) == wanted else run
    finally:
        _drop_aside(git, prepared, ctx, holder, folder)


def _aside(
    git: SyncGit, sub: str, args, *, folder: Path, custom: Path, stop=None, config=(), data: bytes | None = None
) -> gitops.GitRun | Issue:
    """Run one ASIDE_SUBCOMMANDS call in the folder of a new commit; raises ValueError for Custom itself and for any other form."""
    if sub not in ASIDE_SUBCOMMANDS or Path(folder) == Path(custom) or Path(custom) in Path(folder).parents:
        raise ValueError(f"git {sub} is not allowed here")
    _check_aside_args(sub, args, data)
    return _run_local(git, _local_argv(git, sub, args, folder, config), sub, None, data, stop=stop)


def _scripts_folder(ctx: GitContext, custom: Path) -> Path | None:
    """The folder Git takes the user's scripts for Custom from (core.hooksPath or Git's own); None when that cannot be told."""
    found = gitops.run_git(ctx, custom, "rev-parse", "--git-path", "hooks")
    if not _good(found) or not found.stdout.strip():
        return None
    return Path(os.path.abspath(custom / found.stdout.strip()))  # an absolute answer stays as it is


def _has_scripts(ctx: GitContext, custom: Path, folder: Path | None, names) -> bool:
    """True when Git would start one of these scripts of the user for the new commit (also when that cannot be told)."""
    if folder is None or any((folder / name).exists() for name in names):
        return True
    named = gitconfig.run_config(ctx, custom, "config", "--get-regexp", r"^hook\.")  # scripts named in the settings (newer Git)
    return not isinstance(named, gitops.GitRun) or bool(named.stdout.strip())


def _writable(func, path, _exc) -> None:
    try:
        os.chmod(path, 0o700)
        func(path)
    except OSError:
        pass


def _drop_old_asides(ctx: GitContext, custom: Path) -> None:
    """Remove what a combine left that was cut off more than a day ago: its folder and the repository's note of it (IN-02).

    Only folders with the app's own prefix in the folder for temporary files; best effort, nothing of Custom is in them.
    """

    def old(path: Path) -> bool:
        try:
            return time.time() - path.stat().st_mtime > _ASIDE_MAX_AGE
        except OSError:
            return False

    for holder in Path(tempfile.gettempdir()).glob(f"{_ASIDE_PREFIX}*"):
        if old(holder):
            shutil.rmtree(holder, onexc=_writable)
    found = gitops.run_git(ctx, custom, "rev-parse", "--git-path", "worktrees")
    if not _good(found) or not found.stdout.strip():
        return
    for note in (custom / found.stdout.strip()).glob("*/gitdir"):  # it names `<holder>/Custom/.git`
        try:
            holder = Path(note.read_text(encoding="utf-8").strip()).parent.parent
        except (OSError, UnicodeDecodeError):
            continue
        if holder.name.startswith(_ASIDE_PREFIX) and old(note) and not holder.exists():
            shutil.rmtree(note.parent, onexc=_writable)


def _drop_aside(git: SyncGit, prepared: Prepared, ctx: GitContext, holder: Path, folder: Path) -> None:
    """Remove the folder of a combine and the repository's note of it; best effort, nothing of Custom is in it.

    ctx is the one for calls in that folder.
    """
    note = gitops.run_git(ctx, folder, "rev-parse", "--absolute-git-dir") if folder.is_dir() else None
    _apply(git, "worktree", ["remove", "--force", str(folder)], repo=prepared.custom)
    shutil.rmtree(holder, onexc=_writable)
    entry = Path(note.stdout.strip()) if _good(note) and note.stdout.strip() else None
    if entry is not None and entry.parent.name == "worktrees" and entry.is_dir():
        shutil.rmtree(entry, onexc=_writable)  # git could not remove it (a file was held): its own note of the folder goes too


# -- after the write: what is there now, and whose it is --------------------------------------------------------------------


def _index_back(git: SyncGit, prepared: Prepared, rec: _Record) -> list[str]:
    """Give Git's list of files the entries of the recorded commit again where it has the update's; the paths still wrong.

    The list is not a file of the user, and an entry that is neither version (somebody marked an own change for a commit)
    is left alone.
    """

    def wrong() -> list[str]:
        ids = gitops.index_ids(prepared.ctx, prepared.custom)
        if isinstance(ids, Issue):
            return []
        return [c.path for c in rec.changes if c.old_id != c.new_id and ids.get(c.path, "") == c.new_id]

    left = wrong()
    paths = [change.path for change in rec.changes]
    for delay in (0.0, 0.2, 0.4, 0.8):  # another Git program holds the list for a moment when it looks at Custom
        if not left:
            break
        time.sleep(delay)
        _apply(git, "reset", ["-q", rec.before, *_PATHS_FROM_STDIN], repo=prepared.custom, paths=paths)
        left = wrong()
    return left


def output_lines(run) -> tuple[str, ...]:
    if isinstance(run, gitops.GitRun):
        return _clean_lines(run.output.splitlines(), OUTPUT_LINES)
    return _clean_lines([run.text], OUTPUT_LINES)


def _was_ended(run) -> bool:
    """True when Git did not come to its own end: the time limit, or somebody ended it (Git gives a reason for any failure)."""
    if isinstance(run, gitops.GitRun):
        return run.returncode != 0 and not run.stderr.strip()
    return run.code == "git.timeout"


def _after_update(
    git: SyncGit, prepared: Prepared, rec: _Record, run, kept=(), placed: frozenset[str] = frozenset()
) -> Moved | SyncOutcome:
    """Judge a finished update from what Custom is now, never from Git's exit code (T-22-39, T-22-69).

    Git moves the branch only when every file and its list of files are written. So with the branch on the new commit the
    update is complete, and a file that differs was saved by somebody since: the update stays, the save stays on top of it
    as a change that is not committed, and a second line says so. With the branch where it was, Git either wrote nothing
    (it refused, or stopped at once: nothing is undone) or stopped halfway: then the files that hold what it wrote are put
    back, and only those. With the branch anywhere else another program is at work, and no file is touched. placed names the
    added files a step before the move forward wrote: they go again also when Git then refused to replace the others.
    """
    host, branch, ctx, custom = prepared.host, prepared.branch, prepared.ctx, prepared.custom
    texts = prepared.texts
    output = output_lines(run)
    ended_well = _good(run)
    head = gitops.head_commit(ctx, custom) if gitops.current_branch(ctx, custom) == rec.branch else None
    if head == rec.target or (head not in (None, rec.before) and gitops.is_ancestor(ctx, custom, rec.target, head)):
        return _finished(prepared, rec, head, ended_well, output)
    if head != rec.before:
        return SyncOutcome(UPDATE_HALFWAY, Severity.ERROR, texts.moved_elsewhere, host, branch, *kept, output=output)
    said = run.output.lower() if isinstance(run, gitops.GitRun) else ""
    unfinished = not isinstance(run, gitops.GitRun) or _was_ended(run) or any(word in said for word in _NOT_WRITTEN)
    states = [(item, rec.files.look(item, unfinished=unfinished)) for item in rec.files.files
              if item.path not in rec.files.taken]
    theirs = sorted(((item.old or item.new).path for item, state in states if state is pullfiles.State.OTHER), key=str.casefold)
    written = any(state in (pullfiles.State.NEW, pullfiles.State.GONE) for _item, state in states)
    refused = any(word in said for word in _REFUSED)
    custom_in_use = isinstance(run, gitops.GitRun) and classify(_CallView(run)) == gittexts.IN_USE
    in_use_text = gittexts.network_failure(gittexts.IN_USE, prepared.step, host)
    if refused and placed:
        not_listed = _index_back(git, prepared, rec)
        left = sorted({*rec.files.put_back(only=placed).left, *not_listed}, key=str.casefold)
        if left:
            return SyncOutcome(UPDATE_HALFWAY, Severity.ERROR, texts.halfway(left), host, branch, *kept,
                               files=tuple(left), output=output)
    if refused or (not written and not _index_back(git, prepared, rec)):
        # Git replaced nothing: nothing is undone there, whatever the files hold now is somebody's own
        if theirs:
            return uncommitted(prepared, kept, theirs)
        held = locked_files(custom, rec.pairs)
        if held:
            return _in_use(prepared, kept, held)
        text = in_use_text if custom_in_use else texts.failed
        return SyncOutcome(UPDATE_FAILED, Severity.ERROR, text, host, branch, *kept, output=output)
    not_listed = _index_back(git, prepared, rec)
    done = rec.files.put_back(unfinished=unfinished)
    left = sorted({*done.left, *not_listed}, key=str.casefold)
    if left:
        note = texts.kept_meanwhile(done.kept) if done.kept else ""
        return SyncOutcome(UPDATE_HALFWAY, Severity.ERROR, texts.halfway(left), host, branch, *kept,
                           files=tuple(left), output=output, note=note)
    if done.kept:
        return SyncOutcome(UPDATE_FAILED, Severity.ERROR, texts.put_back_kept(done.kept), host, branch, *kept,
                           files=done.kept, output=output)
    named = {path for path in _unlink_names(run) if path.casefold() in {p.casefold() for _l, p in rec.pairs}}
    in_use = sorted(named | set(locked_files(custom, rec.pairs)), key=str.casefold)
    if in_use:
        return SyncOutcome(UPDATE_FAILED, Severity.ERROR, texts.put_back_in_use(in_use), host, branch, *kept,
                           files=tuple(in_use), output=output)
    text = in_use_text if custom_in_use else texts.put_back
    return SyncOutcome(UPDATE_FAILED, Severity.ERROR, text, host, branch, *kept, output=output)


def _finished(prepared: Prepared, rec: _Record, head: str, ended_well: bool, output) -> Moved:
    """A complete move forward: what it changed, and what somebody changed in its files since."""
    texts = prepared.texts
    notes = [] if ended_well else [texts.complete_but]
    status = gitops.status_changes(prepared.ctx, prepared.custom)
    listed = None  # git cannot say what changed: every file of the update is read
    if not isinstance(status, Issue):
        listed = {entry.path.casefold() for entry in status}
        listed |= {folder for path in listed for folder in _ancestors(path)}
    changed = rec.files.not_the_update(listed)
    if changed:
        notes.append(texts.changed_since(prepared.host, changed))
    files = tuple(sorted({path for _letter, path in rec.pairs}, key=str.casefold))
    return Moved(head, files, () if ended_well else output, " ".join(notes))


def _pulled(prepared: Prepared, tip: str, moved: Moved, ahead: int, behind: int) -> SyncOutcome:
    """The outcome of a complete Pull (ahead: how many commits of the user it was combined with)."""
    host = prepared.host
    if ahead:
        text = gittexts.pulled_combined(host, behind, ahead, len(moved.files))
    else:
        text = gittexts.pulled(host, behind, len(moved.files))
    counts = (0, 0)
    if moved.head != tip:
        now = gitops.ahead_behind(prepared.ctx, prepared.custom, "HEAD", tip)
        counts = (now[0], 0) if now is not None and now[1] == 0 else (ahead + 1, 0)
    return SyncOutcome(PULLED, Severity.SUCCESS, text, host, prepared.branch, *counts, tip, files=moved.files,
                       output=moved.output, note=moved.note)


def _unlink_names(run) -> list[str]:
    """The files Git said it could not replace (`unable to unlink old '<file>'`), as written in its own output."""
    if not isinstance(run, gitops.GitRun):
        return []
    return [name.replace("\\", "/") for name in _UNLINK_RE.findall(run.output)]


class _CallView:
    """A GitRun seen as classify() reads a call: its exit code, its output and its error lines."""

    def __init__(self, run: gitops.GitRun):
        self.returncode = run.returncode
        self.stdout = run.stdout
        self.lines = tuple(line for line in run.stderr.splitlines() if line.strip())



# -- Check Address (the Remote window) ---------------------------------------------------------------------------------


def check_address_online(
    address: str,
    *,
    git: SyncGit | None = None,
    stop: Callable[[], bool] | None = None,
    on_step: Callable[[str], None] | None = None,
    root: Path | None = None,
) -> SyncOutcome:
    """Ask the repository at a typed address whether it exists and whether it is empty; nothing is saved (D-08).

    Only called by a press on Check Address. The address goes through gitaddress.check_address first (the form sentence
    is the answer for one that fails, and no process starts), then `ls-remote --heads` on the address itself. root, when
    given, is the collection root: Git then runs in Custom, so the user's settings for that repository apply.
    """
    text = address.strip()
    checked = gitaddress.check_address(text)
    local_test = git is not None and git.allow_file and not text.lower().startswith("https://")
    if isinstance(checked, str) and not local_test:
        return SyncOutcome(BAD_ADDRESS, Severity.ERROR, checked)
    url = text if isinstance(checked, str) else checked.url
    host = "the remote" if isinstance(checked, str) else checked.host
    resolved = _resolve_git(root if root is not None else Path("."), git)
    if isinstance(resolved, SyncOutcome):
        return resolved
    git = resolved
    custom = (Path(root) / OWN_DIR) if root is not None else None
    if not git.allow_file and not gitconfig.sign_in_helper(git.local(), custom or Path("."), url):
        return _refuse(NO_HELPER, gittexts.no_sign_in_helper(host), host)
    step = _stepper(on_step)
    step(f"Contacting {host}...")
    listed = _exec(git, "ls-remote", ["--heads", "--", url], repo=custom, stop=stop, on_line=_progress(step))
    failed = _failure(listed, gittexts.STEP_ADDRESS, host, cancelled_text="Cancelled. Nothing was saved.")
    if failed is not None:
        return failed
    if not parse_heads(listed.stdout):
        return SyncOutcome(ADDRESS_EMPTY, Severity.INFO, gittexts.ADDRESS_EMPTY.format(host=host), host)
    return SyncOutcome(
        ADDRESS_NOT_EMPTY, Severity.INFO, gittexts.ADDRESS_NOT_EMPTY.format(host=host), host,
        note=gittexts.ADDRESS_NOT_EMPTY_NOTE,
    )
