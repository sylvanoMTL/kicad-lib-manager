"""The Git sentences the commit step, the migration precheck and the later Git windows share (Phase 22).

Every text here is copied word for word from sections 9 and 9b of the Phase 22 UI contract: plain
language, no Git jargon (the scan in tests/test_plain_language.py keeps it so). The import's Commit step,
the migration's refusal line, the Commit Changes window and the log all read these constants, so one
sentence has one source. Qt-free and free of Git calls: pure text (it imports only the counting helper).
"""

from .counts import plural

IDENTITY_UNKNOWN = (
    "Git does not know your name and email, so it cannot sign the commit. "
    "Open Git > Git Name and Email... and set them, then try again."
)

GIT_NOT_FOUND = "Git was not found. Install Git for Windows from https://git-scm.com/download/win, then restart the app."

NOT_A_REPOSITORY = (
    "Custom is not a Git repository, so nothing can be committed there. "
    "Create a new collection (Settings > Library Folder > New Library Collection...) "
    "or open one whose Custom is set up for Git."
)

UNFINISHED_STEP = (
    "An earlier Git step was not finished in Custom. "
    "Finish or cancel it with a Git tool outside this app, then try again."
)
UNFINISHED_STEP_PARENT = "an earlier Git step was not finished in the parent repository"

VERSION_UNKNOWN = "Git did not answer, so its version is not known. Reinstall Git for Windows, then restart the app."

# a branch of Custom, and what is not a branch
NO_MAIN_BRANCH = (
    "Custom has no main branch, so there is nothing to switch to. "
    "Create one with a Git tool outside this app, then try again."
)
PARENT_NOT_ON_A_BRANCH = "the parent repository is not on a branch"
NOTHING_TO_SWITCH = "Custom is on branch {branch}, so there is nothing to switch."  # fill {branch} with str.format
NOT_ON_A_BRANCH_COMMIT = "Nothing was committed: Custom is not on a branch. Switch it to main, then try again."
MIGRATION_NOT_ON_A_BRANCH = (
    "Custom is not on a branch. Switch it to main with a Git tool outside this app, then open the migration again."
)
SWITCH_FAILED = (
    "Git could not switch Custom to main, so nothing was committed. "
    "Commit or undo your changes in Custom with a Git tool outside this app, then try again."
)

# a Git step that stopped with an error nobody expected (a crash on the worker, never a refusal)
STEP_CRASHED = (
    "The Git step stopped unexpectedly: {reason}. "
    "Open Git > Commit Changes... again to see what is still waiting."
)  # fill {reason} with str.format

# what pushing means for a commit that was just made
NOT_PUSHED_NO_REMOTE = "Not pushed: Custom has no remote yet. Set one with Git > Remote..."
NOT_PUSHED_PARENT = "Not pushed: push the parent repository with a Git tool outside this app."
NOT_PUSHED_SOME = "Not pushed: Custom has commits that wait. Use Git > Push to send them."  # a remote is set, the count is not known


def too_old(needed: str, found: str) -> str:
    return f"Commits need Git {needed} or newer; Git {found} was found. Update Git for Windows, then try again."


def detached_refused(short: str) -> str:
    """Custom is on an old commit that main does not contain: nothing is switched."""
    return (
        f"Custom is not on a branch: it is on the old commit {short}, which main does not contain. "
        "Nothing was switched or committed. "
        "Switch Custom back to main with a Git tool outside this app, then try again."
    )


def detached_offer(short: str, ahead: int, creates_main: bool) -> str:
    """Custom is on an old commit that is part of main: a switch is offered. The panel adds "Switch to main before committing."."""
    text = (
        f"Custom is not on a branch: it is on the old commit {short}, which is part of main. "
        f"main is {plural(ahead, 'commit')} ahead."
    )
    if creates_main:
        text += " Switching creates a main in Custom that follows the remote's main."
    return text


def detached_behind(short: str) -> str:
    return (
        f"Your main is behind the remote's main and does not contain the commit Custom is on ({short}). "
        "Nothing was switched or committed. Use Git > Pull to bring main up to date, then try again."
    )


def unfinished_timeout(short: str) -> str:
    return (
        f"Committed {short} in Custom, but Git did not finish in time. "
        "Wait a moment, then open Git > History... to check that the commit is there."
    )


def unfinished_failure(short: str, exit_code: int | None = None) -> str:
    """The commit exists but Git reported a problem afterwards; exit_code is None when Git did not run at all."""
    shown = f" (exit code {exit_code})" if exit_code is not None else ""
    return (
        f"Committed {short} in Custom, but Git reported a problem afterwards{shown}. "
        "Open Git > History... to check that the commit is there."
    )


def not_pushed(ahead: int | None, *, remote: bool = False) -> str:
    """The line after a commit in Custom: how many commits wait for Git > Push, or that there is no remote yet.

    ahead is None when it is not known: with remote False Custom has no remote (set one with Git > Remote...), with remote
    True a remote is set and only the count is missing.
    """
    if ahead is None:
        return NOT_PUSHED_SOME if remote else NOT_PUSHED_NO_REMOTE
    if ahead == 1:
        return f"Not pushed: {plural(1, 'commit')} waits. Use Git > Push to send it."
    return f"Not pushed: {plural(ahead, 'commit')} wait. Use Git > Push to send them."
