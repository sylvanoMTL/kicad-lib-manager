"""The only module that reads and writes Git settings: the name and email (GIT-04) and the remote of Custom (GIT-03), Phase 22.

It has its own runner and its own exact subcommand list (config, remote, var), because gitops keeps `config` and
`remote` out of its allow-list on purpose. The runner copies gitops' argv and environment shape (every GIT_* variable
stripped except the four identity ones), so the two never disagree about what Git sees.

The name and email are written for Custom only (the repository's own settings) unless the caller asks for all
repositories of the Windows account, and then only outside a rehearsal (a scratch folder is set). An account-wide
value is replaced only by that request: a Custom-only save never touches the account settings file, not even to create it.
Values are checked before a process starts and travel as separate argv items, never as part of a longer text.

The remote is `origin` of Custom (D-05). Setting, changing and removing it are local and instant: nothing here starts a
network process (D-08). An address is checked by gitaddress before it is written, goes after the option end, and a user
name, password or access key is never written, returned in a reason or shown (D-06).
Qt-free; imports only models, gitops, gitaddress, procs (through gitops' environment), userdirs.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from . import gitaddress, gitops, userdirs
from .gitops import DEFAULT_TIMEOUT, GitContext, GitRun
from .models import Issue, Severity
from .procs import ProcessError, run_process

# The exact subcommands this module may start; anything else raises before a process starts
CONFIG_SUBCOMMANDS = frozenset({"config", "remote", "var"})

# The four phrases of "Set for:" (UI-SPEC section 6, item 2)
SOURCE_CUSTOM = "Custom only"
SOURCE_ACCOUNT = "all your repositories"
SOURCE_OUTSIDE = "Git's own settings outside this app (your Windows account or the computer)"
SOURCE_NOT_SET = "not set"

# The field sentences (without the glyph the window adds)
NAME_BLANK = "Enter your name."
NAME_BAD = "The name cannot contain < or > or line breaks. Remove them."
EMAIL_BLANK = "Enter your email address."
EMAIL_BAD = "Enter an email address such as you@example.com."
REHEARSAL_REFUSAL = "Not available in a rehearsal: your account-wide Git settings are not touched."

NAME_KEY = "user.name"
EMAIL_KEY = "user.email"
_LOCAL = "--local"
_ACCOUNT = "--global"
_REASON_LIMIT = 200

# line breaks (every kind a text can hold), the NUL a command line cannot carry, and the two brackets of a commit header
_NAME_BAD_RE = re.compile("[<>\x00\n\r\x0b\x0c\x1c-\x1e\x85  ]")
_EMAIL_RE = re.compile("[^@\\s<>\x00-\x1f]+@[^@\\s<>\x00-\x1f]+")


@dataclass(frozen=True)
class Identity:
    """What Git uses for Custom and where each part is set. Every text is "" when it is not set.

    name and email are the effective values (an identity variable wins, then Custom's own, then the account's, then
    the computer's); source is one of the four SOURCE_ phrases; own_* are Custom's own settings and account_* the
    account-wide ones, so a caller can tell what a save for one scope would change.
    """

    name: str
    email: str
    source: str
    own_name: str = ""
    own_email: str = ""
    account_name: str = ""
    account_email: str = ""


def name_problem(text: str) -> str | None:
    """The field sentence for a name that cannot be saved, or None when it is fine."""
    if not text.strip():
        return NAME_BLANK
    if _NAME_BAD_RE.search(text):
        return NAME_BAD
    return None


def email_problem(text: str) -> str | None:
    """The field sentence for an email that cannot be saved (one @ with text on both sides, no spaces), or None."""
    if not text.strip():
        return EMAIL_BLANK
    if _EMAIL_RE.fullmatch(text) is None:
        return EMAIL_BAD
    return None


def run_config(
    ctx: GitContext, repo: Path, *args: str, account_file: Path | None = None, timeout: float = DEFAULT_TIMEOUT
) -> GitRun | Issue:
    """Run one git command of CONFIG_SUBCOMMANDS in repo; any exit code comes back as a GitRun, a timeout or OS error as an Issue.

    account_file names the account-wide settings file for this one call (a test's scratch file); the user's own
    environment never does, because gitops' environment strips GIT_CONFIG_GLOBAL.
    Raises ValueError, before anything starts, for a subcommand outside CONFIG_SUBCOMMANDS.
    """
    if not args or args[0] not in CONFIG_SUBCOMMANDS:
        raise ValueError(f"git {args[0] if args else ''} is not allowed here")
    argv = [str(ctx.exe), "-c", "core.quotepath=false", "-C", str(repo), *args]
    env = gitops._env()
    if account_file is not None:
        env["GIT_CONFIG_GLOBAL"] = str(account_file)
    try:
        done = run_process(argv, runner=ctx.runner, env=env, timeout=timeout)
    except ProcessError as e:  # procs names it so no caller imports subprocess; a timeout is the one that matters
        if type(e).__name__ == "TimeoutExpired":
            return Issue(Severity.ERROR, "git.timeout", f"git {args[0]} did not finish within {timeout:g} s")
        return Issue(Severity.ERROR, "git.not_run", f"Could not run git: {e}")
    except OSError as e:
        return Issue(Severity.ERROR, "git.not_run", f"Could not run git: {e.strerror or e}")
    raw = done.stdout if isinstance(done.stdout, bytes) else gitops._text(done.stdout).encode("utf-8")
    return GitRun(done.returncode, gitops._text(done.stdout), gitops._text(done.stderr), raw)


def _reason(run: GitRun | Issue) -> str:
    """One short line that says why a call failed: Git's own first line, or the Issue's text."""
    if isinstance(run, Issue):
        return gitaddress.shown(run.text)
    for line in run.stderr.splitlines():
        text = line.strip()
        for prefix in ("error: ", "fatal: "):
            if text.startswith(prefix):
                text = text[len(prefix):]
        if text:
            return gitaddress.shown(text)[:_REASON_LIMIT]  # Git may name an address; a secret in it is never passed on
    return f"git exited with code {run.returncode}"


def _get(ctx, repo, scope: str | None, key: str, account_file) -> str | Issue:
    """One setting of one scope (None: the merged answer), "" when it is not set. A failure other than "not set" is an Issue."""
    args = ["config", *([scope] if scope else []), "--get", key]
    run = run_config(ctx, repo, *args, account_file=account_file)
    if isinstance(run, Issue):
        return run
    if run.returncode == 1:
        return ""
    if run.returncode != 0:
        return Issue(Severity.ERROR, "gitconfig.read_failed", _reason(run))
    return run.stdout.rstrip("\r\n")


def read_identity(ctx: GitContext, repo: Path, *, account_file: Path | None = None) -> Identity | Issue:
    """The name and email Git uses for repo, with where they come from; an Issue when Git could not be asked.

    Five reads (Custom's own, the account's and the merged answer, for the name and the email) and no write.
    --show-scope is not used (too new for the oldest Git this app supports). A missing setting is "" and, when
    nothing sets either, the source reads "not set"; Git's own guess from the Windows account is never shown.
    """
    values: dict[tuple[str | None, str], str] = {}
    for scope in (_LOCAL, _ACCOUNT, None):
        for key in (NAME_KEY, EMAIL_KEY):
            found = _get(ctx, repo, scope, key, account_file)
            if isinstance(found, Issue):
                return found
            values[(scope, key)] = found
    env = gitops._env()
    env_name = env.get("GIT_AUTHOR_NAME", "")
    env_email = env.get("GIT_AUTHOR_EMAIL", "")
    outside_variables = any(name in env for name in gitops._IDENTITY_VARS)
    own = (values[(_LOCAL, NAME_KEY)], values[(_LOCAL, EMAIL_KEY)])
    account = (values[(_ACCOUNT, NAME_KEY)], values[(_ACCOUNT, EMAIL_KEY)])
    merged = (values[(None, NAME_KEY)], values[(None, EMAIL_KEY)])
    name = env_name or merged[0]
    email = env_email or merged[1]
    if outside_variables and (env_name or env_email):
        source = SOURCE_OUTSIDE
    elif any(own):
        source = SOURCE_CUSTOM
    elif any(account):
        source = SOURCE_ACCOUNT
    elif any(merged) or outside_variables:
        source = SOURCE_OUTSIDE
    else:
        source = SOURCE_NOT_SET
    return Identity(name, email, source, own[0], own[1], account[0], account[1])


def _put(ctx, repo, scope: str, key: str, value: str | None, account_file) -> Issue | None:
    """Set (or, for None, remove) one setting of one scope; the value is its own argv item."""
    if value is None:
        args = ["config", scope, "--unset", key]
    else:
        args = ["config", scope, key, value]
    run = run_config(ctx, repo, *args, account_file=account_file)
    if isinstance(run, Issue):
        return run
    if run.returncode == 5 and value is None:
        return None  # --unset of a setting that is not there: already what was asked
    if run.returncode != 0:
        return Issue(Severity.ERROR, "gitconfig.write_failed", _reason(run))
    return None


def _apply(ctx, repo, changes, account_file) -> Issue | None:
    """Make the changes (scope, key, new value or None) one after the other; on the first failure put every earlier one back."""
    done: list[tuple[str, str, str]] = []
    for scope, key, new in changes:
        before = _get(ctx, repo, scope, key, account_file)
        if isinstance(before, Issue):
            before = ""
        if before == (new or ""):
            continue  # already what was asked
        failure = _put(ctx, repo, scope, key, new, account_file)
        if failure is not None:
            for undo_scope, undo_key, old in reversed(done):
                _put(ctx, repo, undo_scope, undo_key, old or None, account_file)  # best effort: the first failure is reported
            return failure
        done.append((scope, key, before))
    return None


def write_identity(
    ctx: GitContext,
    repo: Path,
    name: str,
    email: str,
    *,
    everywhere: bool = False,
    account_file: Path | None = None,
) -> Issue | None:
    """Save the name and email for Custom only, or with everywhere for all repositories of the Windows account.

    Returns None when saved, or an Issue (nothing is left half-written: an earlier change of the same save is put
    back). Both texts are checked before any process starts. everywhere is refused inside a rehearsal (a scratch
    folder is set) whoever asks, and an existing account-wide value is replaced only by everywhere=True. A save for
    all repositories also removes Custom's own name and email when they differ, so Custom uses the ones just saved.
    account_file is the seam a test points at a scratch file; the user's account settings are the default.
    """
    problem = name_problem(name) or email_problem(email)
    if problem is not None:
        return Issue(Severity.ERROR, "gitconfig.invalid", problem)
    if everywhere:
        if userdirs.scratch_root() is not None:
            return Issue(Severity.ERROR, "gitconfig.rehearsal", REHEARSAL_REFUSAL)
        changes = [(_ACCOUNT, NAME_KEY, name), (_ACCOUNT, EMAIL_KEY, email)]
        for key, value in ((NAME_KEY, name), (EMAIL_KEY, email)):
            own = _get(ctx, repo, _LOCAL, key, account_file)
            if isinstance(own, str) and own and own != value:
                changes.append((_LOCAL, key, None))
        return _apply(ctx, repo, changes, account_file)
    return _apply(ctx, repo, [(_LOCAL, NAME_KEY, name), (_LOCAL, EMAIL_KEY, email)], None)


# -- the remote of Custom (plan 22-13) -------------------------------------------------------------------------------

REMOTE_NAME = "origin"  # D-05: the one remote this app handles
_URL_KEY = f"remote.{REMOTE_NAME}.url"
_PUSH_URL_KEY = f"remote.{REMOTE_NAME}.pushurl"
_HELPER_KEY = "credential.helper"
REMOTE_INVALID = "gitconfig.remote_invalid"


@dataclass(frozen=True)
class Remote:
    """What Custom's remote is set to, as stored.

    url may hold a user part or an access key that another tool wrote: show it only through gitaddress.shown or
    gitaddress.display. push_url is a second address for sending ("" when there is none), more_urls says the
    settings hold more than one address for reading. The text form hides any secret, so a failed test never prints one.
    """

    url: str
    push_url: str = ""
    more_urls: bool = False

    def __repr__(self) -> str:
        return (
            f"Remote(url={gitaddress.shown(self.url)!r}, push_url={gitaddress.shown(self.push_url)!r}, "
            f"more_urls={self.more_urls!r})"
        )


def _values(ctx: GitContext, repo: Path, key: str) -> list[str] | Issue:
    """Every value of one Custom-only setting (`config --local --get-all`); [] when it is not set."""
    run = run_config(ctx, repo, "config", _LOCAL, "--get-all", key)
    if isinstance(run, Issue):
        return run
    if run.returncode == 1:
        return []
    if run.returncode != 0:
        return Issue(Severity.ERROR, "gitconfig.read_failed", _reason(run))
    return [line.rstrip("\r") for line in run.stdout.split("\n") if line.strip()]


def read_remote(ctx: GitContext, repo: Path) -> Remote | Issue | None:
    """The remote of Custom, None when it has none, or an Issue when Git could not be asked. Reads local settings only."""
    urls = _values(ctx, repo, _URL_KEY)
    if isinstance(urls, Issue):
        return urls
    if not urls:
        return None
    pushes = _values(ctx, repo, _PUSH_URL_KEY)
    if isinstance(pushes, Issue):
        return pushes
    return Remote(urls[0], pushes[-1] if pushes else "", len(urls) > 1)


def _same_place(stored: str, url: str) -> bool:
    """True when the stored address names the repository of url (a user part, a trailing slash and `.git` do not matter)."""
    return gitaddress.display(stored) == gitaddress.display(url)


def set_remote(ctx: GitContext, repo: Path, address: str) -> Issue | None:
    """Make address the remote of Custom: add it, or change the one that is set, and drop a second address for sending.

    Another address is another repository: what Git noted about the branches of the old one (the tracking branches, the link
    of a branch to it) goes with it, or every count made without the network would be one against the old repository
    (22-REVIEW WR-06). Only a Custom that is on no branch keeps the notes: the remote's main can be the only main it has, and
    Check Remote corrects them. None when it is saved, or an Issue (the first refusal is the form sentence of an address that fails
    gitaddress.check_address, before any process starts). Local and instant: nothing contacts the remote (D-08). The
    address goes after the option end, so Git can never read it as an option.
    """
    checked = gitaddress.check_address(address)
    if isinstance(checked, str):
        return Issue(Severity.ERROR, REMOTE_INVALID, checked)
    url = checked.url
    current = read_remote(ctx, repo)
    if isinstance(current, Issue):
        return current
    if current is not None and not _same_place(current.url, url) and gitops.current_branch(ctx, repo) is not None:
        removed = remove_remote(ctx, repo)
        if removed is not None:
            return removed
        run = run_config(ctx, repo, "remote", "add", "--", REMOTE_NAME, url)
        if isinstance(run, Issue) or run.returncode != 0:
            run_config(ctx, repo, "remote", "add", "--", REMOTE_NAME, current.url)  # the old address again: nothing was saved
            return run if isinstance(run, Issue) else Issue(Severity.ERROR, "gitconfig.write_failed", _reason(run))
    else:
        if current is not None and current.more_urls:
            # several addresses for reading: set-url refuses that, so every value is replaced by the one that was asked for
            args = ["config", _LOCAL, "--replace-all", _URL_KEY, url]
        else:
            args = ["remote", "add" if current is None else "set-url", "--", REMOTE_NAME, url]
        run = run_config(ctx, repo, *args)
        if isinstance(run, Issue):
            return run
        if run.returncode != 0:
            return Issue(Severity.ERROR, "gitconfig.write_failed", _reason(run))
    # the second address for sending would send somewhere else than Custom reads from: it goes with every save (D-05)
    run = run_config(ctx, repo, "config", _LOCAL, "--unset-all", _PUSH_URL_KEY)
    if isinstance(run, Issue):
        return run
    if run.returncode not in (0, 5):  # 5: there was none, which is what was asked
        return Issue(Severity.ERROR, "gitconfig.write_failed", _reason(run))
    after = read_remote(ctx, repo)
    if isinstance(after, Issue):
        return after
    if after is None or after.url != url or after.push_url or after.more_urls:
        return Issue(Severity.ERROR, "gitconfig.write_failed", "Git did not keep the address")
    return None


def remove_remote(ctx: GitContext, repo: Path) -> Issue | None:
    """Unlink Custom from its remote (its commits stay, nothing on the host is touched). None when done or when none was set."""
    run = run_config(ctx, repo, "remote", "remove", "--", REMOTE_NAME)
    if isinstance(run, Issue):
        return run
    if run.returncode == 2:  # Git's code for "No such remote": already what was asked
        return None
    if run.returncode != 0:
        return Issue(Severity.ERROR, "gitconfig.write_failed", _reason(run))
    return None


def link_branch(ctx: GitContext, repo: Path, branch: str) -> Issue | None:
    """Let the branch of Custom follow the branch of the same name on the remote, as `push -u` does; None when it is set."""
    for key, value in (("remote", REMOTE_NAME), ("merge", f"refs/heads/{branch}")):
        run = run_config(ctx, repo, "config", _LOCAL, f"branch.{branch}.{key}", value)
        if isinstance(run, Issue):
            return run
        if run.returncode != 0:
            return Issue(Severity.ERROR, "gitconfig.write_failed", _reason(run))
    return None


def sign_in_helper(ctx: GitContext, repo: Path, address: str) -> bool:
    """True when Git on this computer has a sign-in helper for this address; a failed read is False.

    `--get-urlmatch` is the question Git asks itself: a helper set for the host only (the GitHub command-line tool writes
    `credential.https://github.com.helper`) counts as well as the general credential.helper (22-REVIEW WR-11). address is
    one that passed gitaddress.check_address, so it holds no secret.
    """
    run = run_config(ctx, repo, "config", "--get-urlmatch", _HELPER_KEY, address)
    return not isinstance(run, Issue) and run.returncode == 0 and bool(run.stdout.strip())
