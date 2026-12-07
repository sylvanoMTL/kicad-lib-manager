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
also changes files of Custom, and for that alone (never the network) it starts the few APPLY_SUBCOMMANDS itself.
Qt-free; imports only models, procs, collection, gitops, gitaddress, gitconfig, gittexts.
"""

import os
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from . import gitaddress, gitconfig, gitops, gittexts, procs
from .collection import OWN_DIR
from .gitops import GitContext
from .models import Issue, Severity

# The only Git subcommands this module starts with the network policy; anything else raises before a start.
SYNC_SUBCOMMANDS = frozenset({"ls-remote", "fetch", "push"})
# The only subcommands a Pull starts that change Custom (never the network): `merge` moves Custom forward to the commit
# the remote holds or combines the two sides, and the three that undo it to the commit recorded before the first write:
# `update-ref` moves the branch back, `reset` takes the added paths out of Git's list of files and `checkout` puts the
# other paths back (plan 22-17). The exact forms are _check_apply_args; anything else raises before a start.
APPLY_SUBCOMMANDS = frozenset({"merge", "checkout", "update-ref", "reset"})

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
UPDATE_FAILED = "update_failed"  # the update did not end well; Custom is as it was before it (nothing written, or undone)
UPDATE_HALFWAY = "update_halfway"  # the update did not end well and the undo could not finish: files are named
PULL_KINDS = frozenset({
    PULLED, NOTHING_TO_PULL, SAME_FILE, NO_IDENTITY, UNCOMMITTED, FILES_IN_USE, UPDATE_FAILED, UPDATE_HALFWAY,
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
        return GitContext(self.exe, self.runner)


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
    at most OUTPUT_LINES lines of what Git said for the Show box, note is the second (amber) line of a Check Address row.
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
    """What a network step needs once every refusal that needs no network has passed."""

    custom: Path
    ctx: GitContext
    url: str
    host: str
    branch: str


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
    if not git.allow_file and not gitconfig.sign_in_helper(ctx, custom):
        return _refuse(NO_HELPER, gittexts.no_sign_in_helper(host), host, branch)
    if gitops.head_commit(ctx, custom) is None:
        return _refuse(NO_COMMITS, gittexts.NO_COMMITS, host, branch)
    return Prepared(custom, ctx, url, host, branch)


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
        return None
    step("Receiving changes...")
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


def _commits_to_send(ctx: GitContext, custom: Path) -> int | None:
    """How many commits of HEAD no remote-tracking branch of the remote holds (from what is known here; no network)."""
    run = gitops.run_git(ctx, custom, "rev-list", "--count", "HEAD", "--not", f"--remotes={_REMOTE}")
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
    """(flag, reason) of the one branch's status line of `push --porcelain`, or None when Git printed none (research A3).

    A line is `<flag>\\t<from>:<to>\\t<summary>`: flag " " a fast-forward (summary old..new), "*" a new branch, "=" up to date,
    "!" refused (summary `[rejected] (fetch first)` ...). The result is read from these lines, never from Git's prose.
    """
    ref = f"refs/heads/{branch}:refs/heads/{branch}"
    for raw in stdout.splitlines():
        line = raw.rstrip("\r")
        if len(line) < 2 or line[1] != "\t":
            continue
        _flag, _, rest = line.partition("\t")
        summary, _, reason = rest.partition("\t")
        if summary == ref:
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

    Only called by a press on Git > Push. One push of `refs/heads/<branch>:refs/heads/<branch>` with machine-readable
    output: all the missing commits of that one branch in one step, or nothing. No option that forces, deletes or adds
    tags exists here (the exact argument list is pinned by a test) and the user's own settings that could widen it are
    switched off (PUSH_POLICY). A remote that has news is never overwritten: the push is refused and the answer says
    to pull first. `-u` links the branch on the first push, so later counts are known. on_count gets the number of
    commits about to be sent (counted here, without the network). After a Cancel or a lost connection the outcome says
    only what is certain (uncertain=True when the commits had begun to be sent).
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
    expected = _commits_to_send(ctx, custom)
    if expected is not None and on_count is not None:
        on_count(expected)
    if stop is not None and stop():
        return SyncOutcome(CANCELLED, Severity.INFO, gittexts.PUSH_CANCELLED, host, branch)
    args = ["--porcelain", "--progress"]
    if not _branch_linked(ctx, custom, branch):
        args.append("-u")
    args += [_REMOTE, f"refs/heads/{branch}:refs/heads/{branch}"]
    step(gittexts.contacting(host))
    sending = [False]
    progress = _progress(step)

    def watch(line: str) -> None:
        if line.strip().lower().startswith(_SENDING):
            sending[0] = True
        progress(line)

    run = _exec(git, "push", args, repo=custom, stop=stop, on_line=watch, timeout=PUSH_TIMEOUT)
    return _push_result(root, git, prepared, run, expected, sending[0], stop, on_step)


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
        tip = gitops.head_commit(ctx, custom) or ""
        known = 0 if tip else None  # the remote's branch now is this commit: nothing to send, nothing to pull
        if flag == "=":
            return SyncOutcome(NOTHING_TO_PUSH, Severity.INFO, gittexts.nothing_to_push(host), host, branch, known, known, tip)
        count = expected if flag == "*" else _pushed_count(ctx, custom, status[1], expected)
        return SyncOutcome(PUSHED, Severity.SUCCESS, gittexts.pushed(host, branch, count), host, branch, known, known, tip)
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


# -- Pull (plans 22-16 and 22-17, D-07, GIT-03) ---------------------------------------------------------------------------

_PATHS_FROM_STDIN = ["--pathspec-from-file=-", "--pathspec-file-nul"]
_BRANCH_REF_RE = re.compile(r"refs/heads/[A-Za-z0-9_][A-Za-z0-9._/+#@=,-]*")
_UNLINK_RE = re.compile(r"unable to unlink old '(.+?)'")


def _full_id(text) -> bool:
    return isinstance(text, str) and _SHA_RE.fullmatch(text) is not None


def _check_apply_args(sub: str, args, paths) -> None:
    """Raise ValueError, before anything starts, unless sub and args are one of the forms a Pull uses (and nothing else).

    merge: the move forward of one full id, the combine of one full id with the one message, or the abort. checkout and
    reset: one full id and a non-empty list of paths from stdin (never a hard or a merge reset, never without paths).
    update-ref: one branch, the new full id and the full id it must still be at.
    """
    args = list(args)
    ok = False
    if sub == "merge":
        move = len(args) == 2 and args[0] == "--ff-only" and _full_id(args[1])
        combine = (
            len(args) == 7 and args[:5] == ["--no-ff", "--no-edit", "-X", "no-renames", "-m"] and bool(args[5])
            and not args[5].startswith("-") and _full_id(args[6])
        )
        ok = move or combine or args == ["--abort"]
    elif sub == "checkout":
        ok = len(args) == 3 and _full_id(args[0]) and args[1:] == _PATHS_FROM_STDIN and bool(paths)
    elif sub == "reset":
        ok = len(args) == 4 and args[0] == "-q" and _full_id(args[1]) and args[2:] == _PATHS_FROM_STDIN and bool(paths)
    elif sub == "update-ref":
        ok = len(args) == 3 and _BRANCH_REF_RE.fullmatch(args[0]) is not None and _full_id(args[1]) and _full_id(args[2])
    if not ok:
        raise ValueError(f"git {sub} {' '.join(args)} is not a form a pull uses")


def _apply_argv(git: SyncGit, sub: str, args, repo: Path) -> list[str]:
    """The argv of one local call that changes files; raises ValueError, before anything starts, outside the Pull's forms."""
    if sub not in APPLY_SUBCOMMANDS:
        raise ValueError(f"git {sub} is not allowed here")
    _check_apply_args(sub, args, True)
    argv = [str(git.exe), "--literal-pathspecs"]
    for item in _APPLY_CONFIG:
        argv += ["-c", item]
    return [*argv, "-C", str(repo), sub, *args]


def _apply(git: SyncGit, sub: str, args, *, repo: Path, timeout: float = APPLY_TIMEOUT, paths=()) -> gitops.GitRun | Issue:
    """Run one APPLY_SUBCOMMANDS call to its end; any exit code comes back as a GitRun, a timeout or OS error as an Issue.

    Local only (no network policy, no sign-in) and never cancellable: the user's own scripts run as for a commit. paths
    (checkout and reset) go to Git on stdin, NUL-separated and literal.
    """
    if sub in APPLY_SUBCOMMANDS:
        _check_apply_args(sub, args, paths)  # a checkout or reset without paths raises too
    argv = _apply_argv(git, sub, args, repo)
    env = gitops._env()
    env.update(_APPLY_ENV)
    options = {"input": b"".join(path.encode("utf-8") + b"\0" for path in paths)} if paths else {}
    try:
        done = procs.run_process(argv, runner=git.runner, env=env, timeout=timeout, **options)
    except procs.ProcessError:  # a timeout (subprocess.TimeoutExpired is one)
        return Issue(Severity.ERROR, "git.timeout", f"git {sub} did not finish within {timeout:g} s")
    except OSError as e:
        return Issue(Severity.ERROR, "git.not_run", f"Could not run git: {e.strerror or e}")
    raw = done.stdout if isinstance(done.stdout, bytes) else gitops._text(done.stdout).encode("utf-8")
    return gitops.GitRun(done.returncode, gitops._text(done.stdout), gitops._text(done.stderr), raw)


def _ancestors(path: str) -> list[str]:
    """The folders a path lies in, shortest first: `a/b/c.txt` gives `a` and `a/b`."""
    parts = path.split("/")
    return ["/".join(parts[:end]) for end in range(1, len(parts))]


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


def uncommitted_in_the_way(custom: Path, status, changes) -> list[str]:
    """The paths of Custom the update would overwrite or that stand where it writes, with work that is not committed.

    `status` is gitops.status_changes (every changed, staged, deleted or untracked path, whatever its code) and `changes`
    is gitops.changed_between from Custom's commit to the remote's: the paths the update writes or deletes. A path counts
    when it is one of them, lies inside a folder the update replaces by a file, or is a file where the update wants a
    folder, always compared without regard to letter case (two paths that differ only by case are one file on Windows).
    A path the update adds that exists on the disk although Git does not list it (a file the ignore rules hide) counts
    too: Git would overwrite it silently. Sorted, each path once.
    """
    touched = {path.casefold() for _letter, path in changes}
    folders = {folder for path in touched for folder in _ancestors(path)}
    found: dict[str, str] = {}
    for entry in status:
        folded = entry.path.casefold()
        if folded in touched or folded in folders or any(folder in touched for folder in _ancestors(folded)):
            found.setdefault(folded, entry.path)
    for letter, path in changes:
        if letter != "A" or path.casefold() in found or any(folder in found for folder in map(str.casefold, _ancestors(path))):
            continue  # already named, or named through the file that stands where its folder should be
        target = custom / path
        if os.path.lexists(target) or any((custom / folder).is_file() for folder in _ancestors(path)):
            found.setdefault(path.casefold(), path)
    return sorted(found.values(), key=str.casefold)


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
    both sides changed refuses the update (nothing is mixed), a combining commit needs a Git name and email and no file
    marked for a commit, files with changes that are not committed must not lie where the update writes, no file the
    update replaces may be held open by another program, and no unfinished Git step may be in Custom. Then Custom moves
    forward to exactly that commit (only the remote has news) or takes the remote's changes in one new commit (both
    sides changed different files). on_apply is told right before the first file is written: from there on Cancel is off.
    Whatever fails after that, Custom is put back to the commit recorded before the first write, or the answer names what
    could not be put back (_run_update).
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
    """What is written down before the first write, so a failure can be undone against it and never against HEAD."""

    before: str  # the full id of the commit Custom is on
    branch: str
    status: tuple  # (code, path) of every change that was there
    changes: tuple  # (letter, path) of every path the update writes or deletes
    combine: bool
    new_folders: tuple  # folders the update would create (they do not exist now)
    existing: frozenset  # added paths that were on the disk already (never deleted by the undo)


def _status_key(entries) -> list:
    return sorted((entry.code, entry.path) for entry in entries)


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
    theirs = gitops.changed_between(ctx, custom, base, tip)  # what the update writes (nothing of ours is touched)
    status = gitops.status_changes(ctx, custom)
    before = gitops.head_commit(ctx, custom)
    if isinstance(theirs, Issue) or isinstance(status, Issue) or before is None:
        return _other(host, gittexts.STEP_PULL)
    kept = (ahead, behind, tip)  # the counts every answer from here on carries
    if ahead:
        mine = gitops.changed_between(ctx, custom, base, before)
        if isinstance(mine, Issue):
            return _other(host, gittexts.STEP_PULL)
        same = overlap(mine, theirs)
        if same:  # both sides changed the same file: nothing is written, no library file ever holds two versions
            return SyncOutcome(SAME_FILE, Severity.ERROR, gittexts.pull_same_file(host, same), host, branch, *kept,
                               files=tuple(same))
        if not gitops.identity_known(ctx, custom):  # the combining commit needs a name and email
            return SyncOutcome(NO_IDENTITY, Severity.ERROR, gittexts.PULL_NO_IDENTITY, host, branch, *kept)
    in_the_way = uncommitted_in_the_way(custom, status, theirs)
    if in_the_way:
        return SyncOutcome(UNCOMMITTED, Severity.ERROR, gittexts.pull_uncommitted(in_the_way), host, branch, *kept,
                           files=tuple(in_the_way))
    if ahead:
        waiting = staged_paths(status)  # Git refuses to combine two sets of commits while a file is marked for a commit
        if waiting:
            return SyncOutcome(UNCOMMITTED, Severity.ERROR, gittexts.pull_waiting_for_a_commit(waiting), host, branch,
                               *kept, files=tuple(waiting))
    held = locked_files(custom, theirs)
    if held:
        return SyncOutcome(FILES_IN_USE, Severity.ERROR, gittexts.pull_in_use(held), host, branch, *kept, files=tuple(held))
    if gitops.busy_operation(ctx, custom) is not None:
        return _refuse(UNFINISHED, gittexts.UNFINISHED_STEP, host, branch)
    if stop is not None and stop():
        return SyncOutcome(CANCELLED, Severity.INFO, gittexts.PULL_CANCELLED, host, branch)
    added = [path for letter, path in theirs if letter == "A"]
    folders = sorted({folder for path in added for folder in _ancestors(path) if not os.path.lexists(custom / folder)})
    record = _Record(
        before, branch, tuple((entry.code, entry.path) for entry in status), tuple(theirs), bool(ahead), tuple(folders),
        frozenset(path for path in added if os.path.lexists(custom / path)),
    )
    step(gittexts.PULL_UPDATING)
    if on_apply is not None:
        on_apply()  # Cancel ends here: the files are written now
    if ahead:
        args = ["--no-ff", "--no-edit", "-X", "no-renames", "-m", gittexts.COMBINE_MESSAGE.format(host=host), tip]
    else:
        args = ["--ff-only", tip]
    run = _apply(git, "merge", args, repo=custom)
    return _after_update(git, prepared, tip, record, run, ahead, behind)


def _parents(ctx: GitContext, custom: Path, commit: str) -> list[str] | None:
    run = gitops.run_git(ctx, custom, "rev-list", "--parents", "-n", "1", commit)
    if not isinstance(run, gitops.GitRun) or run.returncode != 0:
        return None
    parts = run.stdout.split()
    return parts[1:] if parts and parts[0] == commit else None


def _is_the_update(ctx: GitContext, custom: Path, rec: _Record, tip: str, commit: str | None) -> bool:
    """True when `commit` is the commit this Pull itself puts on the branch: the remote's, or the one that combines it."""
    if commit is None:
        return False
    if not rec.combine:
        return commit == tip
    return _parents(ctx, custom, commit) == [rec.before, tip]


def _complete(ctx: GitContext, custom: Path, rec: _Record, tip: str) -> bool:
    """True when the update is all there: the branch is on the new commit, no step is unfinished and every path of it is
    exactly what that commit holds (no changed, missing or extra file among them)."""
    if gitops.current_branch(ctx, custom) != rec.branch:
        return False
    if not _is_the_update(ctx, custom, rec, tip, gitops.head_commit(ctx, custom)):
        return False
    if gitops.busy_operation(ctx, custom) is not None:
        return False
    if gitops.unmerged_paths(ctx, custom) != []:
        return False
    now = gitops.status_changes(ctx, custom)
    if isinstance(now, Issue):
        return False
    touched = {path.casefold() for _letter, path in rec.changes}
    return not any(entry.path.casefold() in touched for entry in now)


def _differences(ctx: GitContext, custom: Path, rec: _Record) -> tuple[bool, list[str]]:
    """(the branch is on the recorded commit with no unfinished step, the files that are not as they were recorded)."""
    on_before = (
        gitops.current_branch(ctx, custom) == rec.branch
        and gitops.head_commit(ctx, custom) == rec.before
        and gitops.busy_operation(ctx, custom) is None
    )
    now = gitops.status_changes(ctx, custom)
    if isinstance(now, Issue):
        return on_before, ["(the list of changes could not be read)"]
    recorded = sorted((code, path) for code, path in rec.status)
    if _status_key(now) == recorded:
        return on_before, []
    names = {path for _code, path in set(recorded) ^ set(_status_key(now))}
    return on_before, sorted(names, key=str.casefold)


def _undo(git: SyncGit, prepared: Prepared, tip: str, rec: _Record) -> None:
    """Put Custom back to the commit recorded before the first write (T-22-39, T-22-40); the caller checks the result.

    In this order, each step on its own and always against `rec.before`, never against HEAD: the merge is aborted only when
    one is in progress; the branch moves back only when it stands on the very commit this Pull put there (and only from
    that commit); the added paths leave Git's list of files and, when they were not on the disk before, the disk (with the
    folders the update created); the other paths are checked out from `rec.before`, one by one when the whole fails.
    Only the paths of the update are touched: the user's own changed, staged and untracked files are never in these lists.
    When the branch cannot be moved back the files are left as they are: Custom then stays on the newer commit, a state
    Git understands, instead of an old copy of the files under a new commit that a later commit would record by mistake.
    """
    ctx, custom = prepared.ctx, prepared.custom
    if gitops.busy_operation(ctx, custom) == "a merge":
        _apply(git, "merge", ["--abort"], repo=custom)
    current = gitops.head_commit(ctx, custom)
    if current != rec.before and gitops.current_branch(ctx, custom) == rec.branch and _is_the_update(ctx, custom, rec, tip, current):
        _apply(git, "update-ref", [f"refs/heads/{rec.branch}", rec.before, current], repo=custom)
    if gitops.head_commit(ctx, custom) != rec.before:
        return
    added = [path for letter, path in rec.changes if letter == "A"]
    if added:
        _apply(git, "reset", ["-q", rec.before, *_PATHS_FROM_STDIN], repo=custom, paths=added)
        for path in added:
            if path not in rec.existing:
                try:
                    os.unlink(custom / path)
                except OSError:
                    pass  # still held or already gone: the check below names it when it matters
        for folder in sorted(rec.new_folders, key=len, reverse=True):
            try:
                os.rmdir(custom / folder)  # only an empty folder the update itself created
            except OSError:
                pass
    held_back = [path for letter, path in rec.changes if letter in ("M", "D", "T")]
    if held_back:
        args = [rec.before, *_PATHS_FROM_STDIN]
        run = _apply(git, "checkout", args, repo=custom, paths=held_back)
        if not (isinstance(run, gitops.GitRun) and run.returncode == 0):
            for path in held_back:  # one held file must not keep the others from being put back
                _apply(git, "checkout", args, repo=custom, paths=[path])


def _output_lines(run) -> tuple[str, ...]:
    if isinstance(run, gitops.GitRun):
        return _clean_lines(run.output.splitlines(), OUTPUT_LINES)
    return _clean_lines([run.text], OUTPUT_LINES)


def _after_update(
    git: SyncGit, prepared: Prepared, tip: str, rec: _Record, run, ahead: int, behind: int
) -> SyncOutcome:
    """Judge a finished update from what Custom is now, never from Git's exit code (T-22-39).

    All there (the branch on the new commit, no unfinished step, every path equal to that commit) is a success, with a
    warning line when Git did not end well afterwards (a script of the user). Anything else is undone to the recorded
    commit, and the answer says only what is certain: nothing was changed, the update was undone, or what could not be
    put back.
    """
    host, branch, ctx, custom = prepared.host, prepared.branch, prepared.ctx, prepared.custom
    output = _output_lines(run)
    ended_well = isinstance(run, gitops.GitRun) and run.returncode == 0
    if _complete(ctx, custom, rec, tip):
        files = tuple(sorted({path for _letter, path in rec.changes}, key=str.casefold))
        if rec.combine:
            text = gittexts.pulled_combined(host, behind, ahead, len(files))
            now_ahead = gitops.ahead_behind(ctx, custom, "HEAD", tip)
            counts = (now_ahead[0], 0) if now_ahead is not None and now_ahead[1] == 0 else (ahead + 1, 0)
        else:
            text = gittexts.pulled(host, behind, len(files))
            counts = (0, 0)
        return SyncOutcome(PULLED, Severity.SUCCESS, text, host, branch, *counts, tip, files=files, output=() if ended_well else output,
                           note="" if ended_well else gittexts.UPDATE_WARNING)
    kept = (ahead, behind, tip)
    on_before, differing = _differences(ctx, custom, rec)
    if on_before and not differing:  # nothing was written (Git refused at the start, or put nothing in)
        text = gittexts.PULL_FAILED_UNCHANGED
        if isinstance(run, gitops.GitRun) and classify(_CallView(run)) == gittexts.IN_USE:
            text = gittexts.network_failure(gittexts.IN_USE, gittexts.STEP_PULL, host)
        return SyncOutcome(UPDATE_FAILED, Severity.ERROR, text, host, branch, *kept, output=output)
    _undo(git, prepared, tip, rec)
    on_before, differing = _differences(ctx, custom, rec)
    if not on_before:
        if gitops.head_commit(ctx, custom) == rec.before and gitops.busy_operation(ctx, custom) is not None:
            text = gittexts.UPDATE_HALFWAY_OPEN  # the commit is back, but Git still holds the combine open
        else:
            text = gittexts.UPDATE_HALFWAY_BRANCH
        return SyncOutcome(UPDATE_HALFWAY, Severity.ERROR, text, host, branch, *kept, files=(), output=output)
    if differing:
        return SyncOutcome(UPDATE_HALFWAY, Severity.ERROR, gittexts.update_halfway(differing), host, branch, *kept,
                           files=tuple(differing), output=output)
    named = {path for path in _unlink_names(run) if path.casefold() in {p.casefold() for _l, p in rec.changes}}
    in_use = sorted(named | set(locked_files(custom, rec.changes)), key=str.casefold)
    if in_use:
        return SyncOutcome(UPDATE_FAILED, Severity.ERROR, gittexts.update_undone_in_use(in_use), host, branch, *kept,
                           files=tuple(in_use), output=output)
    return SyncOutcome(UPDATE_FAILED, Severity.ERROR, gittexts.PULL_UNDONE, host, branch, *kept, output=output)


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
    if not git.allow_file and not gitconfig.sign_in_helper(git.local(), custom or Path(".")):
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
