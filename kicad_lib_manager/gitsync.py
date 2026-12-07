"""The only module that lets Git talk to the user's own remote: Check Remote, Check Address and Push now, Pull later (Phase 22-14 and 22-15, GIT-03).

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
the commit counts, the stored remote) go through gitops and gitconfig; only SYNC_SUBCOMMANDS touch the network.
Qt-free; imports only models, procs, collection, gitops, gitaddress, gitconfig, gittexts.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from . import gitaddress, gitconfig, gitops, gittexts, procs
from .collection import OWN_DIR
from .gitops import GitContext
from .models import Issue, Severity

# The only Git subcommands this module starts with the network policy; anything else raises before a start.
# Pull adds its own names in plans 22-16 and 22-17.
SYNC_SUBCOMMANDS = frozenset({"ls-remote", "fetch", "push"})

NET_TIMEOUT = 600.0  # ls-remote and fetch: a sign-in can take long, so no shorter overall limit; the stall guard ends a dead line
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
    if not gitops.has_ref(ctx, custom, tip):
        step("Receiving changes...")
        refspec = f"+refs/heads/{branch}:refs/remotes/{_REMOTE}/{branch}"
        fetched = _exec(
            git, "fetch", ["--no-tags", "--no-recurse-submodules", "--progress", "--", _REMOTE, refspec],
            repo=custom, stop=stop, on_line=_progress(step),
        )
        failed = _failure(fetched, gittexts.STEP_CHECK, host, cancelled_text=cancelled)
        if failed is not None:
            return failed
        if not gitops.has_ref(ctx, custom, tip):
            return _other(host, gittexts.STEP_CHECK, fetched)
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
