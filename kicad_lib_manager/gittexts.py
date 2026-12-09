"""The Git sentences the commit step, the migration precheck and the later Git windows share (Phase 22).

Every text here is copied word for word from sections 9 and 9b of the Phase 22 UI contract: plain
language, no Git jargon (the scan in tests/test_plain_language.py keeps it so). The import's Commit step,
the migration's refusal line, the Commit Changes window and the log all read these constants, so one
sentence has one source. Qt-free and free of Git calls: pure text (it imports only the counting helper).
"""

from collections.abc import Callable
from dataclasses import dataclass

from .counts import names, plural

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

FILES_NOT_LISTED = "Git could not list the files of Custom. Close other programs that use Custom, then try again."

# nothing to commit: the strip of the Commit step, and the answer of a commit that has nothing to do
NOTHING_NEW = "Nothing to commit: Custom already holds these files"
NOTHING_TO_RECORD = "Nothing to commit: the deleted files were never committed, so Git has nothing to record"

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
NOT_PUSHED_NO_REMOTE = "Not pushed: Custom has no remote yet. Use Git > Remote... to set one."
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
        "Nothing was switched or committed. "
        "Switch Custom to main and pull with a Git tool outside this app (for example GitHub Desktop), then try again."
    )


def unchecked_content(files: str, count: int) -> str:
    """A commit that holds other content than the check before it judged: another program saved a file in between."""
    who = "it was" if count == 1 else "they were"
    return (
        f"{files} changed while {who} being committed, so the commit holds content that was not checked. "
        "Use Libraries > Check Atomic Parts... to check it, then commit a correction if it needs one."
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


# -- the network steps: Check Remote, Check Address, Push and Pull (plans 22-14 to 22-17, UI-SPEC sections 4 and 4b) ----
# One sentence has one source for every step: each failure is a function of the step it happened in and of the host,
# so Check Remote, Push and Pull never word the same failure twice. A sentence never holds a user name, a password or
# an address: only the host. Every error says what is wrong and what to do next.

STEP_CHECK = "check"  # Git > Check Remote
STEP_PUSH = "push"
STEP_PULL = "pull"
STEP_ADDRESS = "address"  # Check Address in the Remote window: nothing of Custom is involved
STEP_UNDO = "undo"  # Undo This Commit in the History window: no network step, but it moves Custom forward as a Pull does

# The keys of a network failure, in the fixed order of research A3 (gitsync.classify returns one of them)
NOT_REACHABLE = "not_reachable"
STALLED = "stalled"
SIGN_IN = "sign_in"
NOT_FOUND = "not_found"
REJECTED_NEWS = "rejected_news"
PRIVATE_EMAIL = "private_email"
PROTECTED_BRANCH = "protected_branch"
TOO_LARGE = "too_large"
REJECTED_OTHER = "rejected_other"
UNSUPPORTED = "unsupported_address"
IN_USE = "in_use"
OTHER_FAILURE = "other"
TIMED_OUT = "timed_out"

_NOTHING = {  # Check Remote's own sentences say it in their own words ("so nothing was checked") or need nothing
    STEP_CHECK: "",
    STEP_PUSH: "Nothing was sent.",
    STEP_PULL: "Nothing was changed.",
    STEP_ADDRESS: "",
    STEP_UNDO: "Nothing was changed.",
}

CHECK_CANCELLED = "Cancelled. Nothing was changed."
PUSH_CANCELLED = "Cancelled. Nothing was sent."

# What is refused before any network process starts (UI-SPEC section 4b); none of them names an address
NO_REMOTE = "No remote is set. Use Git > Remote... to add one."
NO_COMMITS = "Custom has no commits yet. Commit your parts first."
REMOTE_NOT_HTTPS = (
    "The remote of Custom is not an https web address, so this app cannot use it. "
    "Open Git > Remote... and save the https address of the repository."
)
REMOTE_HAS_SECRET = (
    "Remove the user name and password from the address. Git asks you to sign in when you push, "
    "so paste only the web address of the repository. "
    "Open Git > Remote... and save the address again, then try again."
)
REMOTE_TWO_ADDRESSES = (
    "Custom sends to a different address than it reads from. Save the address again in Git > Remote..., then try again."
)
NOT_ON_A_BRANCH_SYNC = (
    "Custom is not on a branch, and Git can only push or pull a branch. "
    "Switch Custom to main (Git > Commit Changes... offers it), then try again."
)
REMOTE_UNREADABLE = (
    "The remote of Custom could not be read: {reason}. Close any program that is using Custom, then try again."
)  # fill {reason} with str.format; the caller passes a reason that holds no secret
GIT_NOT_STARTED = "Git could not be started. Restart the app, then try again."


def no_sign_in_helper(host: str) -> str:
    return (
        f"Git on this computer has no sign-in helper, so it cannot sign in to {host}. "
        "Reinstall Git for Windows and keep the sign-in helper option ticked, then try again."
    )


def not_made_from_custom(host: str) -> str:
    return (
        f"{host} already holds different work: that repository was not made from Custom "
        "(for example, it was created with a README). Nothing was sent or changed. "
        "Create a new empty repository (no README, no .gitignore, no licence), then use Git > Remote... to link Custom to it."
    )


def network_failure(key: str, step: str, host: str, branch: str = "") -> str:
    """The plain sentence of one failure key in one step (without a glyph); the host (and, for a protected branch, the
    branch) are the only names in it."""
    nothing = _NOTHING[step]
    spaced = f" {nothing}" if nothing else ""
    if key == REJECTED_NEWS:
        return (
            f"{host} did not accept the push because it holds commits you do not have. {nothing or 'Nothing was sent.'} "
            "Use Git > Pull first, then push again."
        )
    if key == REJECTED_OTHER:
        return f"{host} refused the push. {nothing or 'Nothing was sent.'} Press Show for the reason it gave."
    if key == PRIVATE_EMAIL:
        return (
            "GitHub refused the push because your newest commit carries a private email address. "
            f"{nothing or 'Nothing was sent.'} "
            "Open Git > Git Name and Email... and use the private address GitHub shows in Settings > Emails "
            "(it ends in @users.noreply.github.com), make a new commit, then push again."
        )
    if key == PROTECTED_BRANCH:
        where = branch or "that branch"
        return (
            f"{host} does not let you push straight to {where}. {nothing or 'Nothing was sent.'} "
            f"Change the protection of that branch on {host}, then push again."
        )
    if key == TOO_LARGE:
        return (
            f"{host} refused the push because a file is larger than it accepts (100 MB on GitHub). "
            f"{nothing or 'Nothing was sent.'} Press Show to see which file."
        )
    if key == NOT_REACHABLE:
        advice = "Check your internet connection, then try again." if step == STEP_ADDRESS else (
            "Check your internet connection and the address in Git > Remote..., then try again."
        )
        return f"Could not reach {host}.{spaced} {advice}"
    if key == SIGN_IN:
        if step == STEP_ADDRESS:
            return (
                f"{host} asked for a sign-in. Git opens your browser to sign in the first time you push or pull; "
                "this app never sees your password."
            )
        if step == STEP_CHECK:
            return f"{host} did not accept your sign-in, so nothing was checked. Try again and sign in when the browser opens."
        return f"{host} did not accept your sign-in.{spaced} Try again and sign in when the browser opens."
    if key == NOT_FOUND:
        tail = "Check the address." if step == STEP_ADDRESS else "Open Git > Remote... and check the address."
        return f"{host} says this repository does not exist, or you may not use it.{spaced} {tail}"
    if key in (TIMED_OUT, STALLED):
        return f"{host} did not answer in time, so the step was stopped.{spaced} Check your internet connection, then try again."
    if key == IN_USE:
        return f"Another program is using Custom right now. {nothing or 'Nothing was changed.'} Close it (or wait a few minutes), then try again."
    if key == UNSUPPORTED:
        # the address itself is an https one (it was checked before anything started): a setting rewrites it (22-REVIEW WR-10)
        return (
            f"A Git setting on this computer sends the address of {host} another way than https, and this app uses only "
            f"https.{spaced} Remove the line that rewrites {host} (insteadOf or pushInsteadOf) from your Git settings, "
            "then try again."
        )
    if step == STEP_ADDRESS:
        return f"Git could not check {host}. Check the address, then press Check Address again."
    if step == STEP_UNDO:
        return UNDO_FAILED
    closing = nothing or "Nothing was changed."
    return f"Git could not finish with {host}. {closing} Press Show to see what Git said, then try again."


def check_up_to_date(host: str) -> str:
    return f"{host}: Custom is up to date."


def check_news(host: str, ahead: int, behind: int) -> str:
    """`github.com: you have 2 commits to push and 1 commit to pull.`; a part that is 0 is left out."""
    if ahead and behind:
        return f"{host}: you have {plural(ahead, 'commit')} to push and {plural(behind, 'commit')} to pull."
    if ahead:
        return f"{host}: you have {plural(ahead, 'commit')} to push."
    return f"{host} has {plural(behind, 'commit')} to pull."


def check_empty(host: str, ahead: int) -> str:
    return f"{host} is empty: you have {plural(ahead, 'commit')} to push."


def check_no_branch(host: str, branch: str, ahead: int) -> str:
    return f"{host} has no branch {branch} yet: you have {plural(ahead, 'commit')} to push."


# Push (plan 22-15, UI-SPEC section 4): a result is certain or says what is not known and how to find out (Check Remote)
def pushed(host: str, branch: str, count: int | None) -> str:
    """`Pushed 2 commits to github.com (branch main).`; the count is left out when it could not be counted."""
    if count is None:
        return f"Pushed to {host} (branch {branch})."
    return f"Pushed {plural(count, 'commit')} to {host} (branch {branch})."


def nothing_to_push(host: str) -> str:
    return f"Nothing to push: {host} already has all your commits."


def push_scope(address: str, branch: str) -> str:
    """What a Push sends and where, for the step window (the address is `host/owner/repository`, never a secret)."""
    return (
        f"This sends the commits of Custom (branch {branch}) to {address}. "
        "Parts that are not committed yet are not sent."
    )


def push_unknown(host: str) -> str:
    """The connection ended after the commits began to be sent: whether they arrived is not known."""
    return (
        f"The connection to {host} stopped while your commits were being sent, so it is not known whether they arrived. "
        f"Press Git > Check Remote to see what {host} has, then push again if commits are still waiting."
    )


def push_cancelled_unknown(host: str) -> str:
    """Cancel pressed after the commits began to be sent: whether they arrived is not known."""
    return (
        f"Cancelled while your commits were being sent, so it is not known whether {host} received them. "
        f"Press Git > Check Remote to see what {host} has."
    )


# Pull (plan 22-16, UI-SPEC sections 4 and 4b): an update changes files of Custom, so every refusal says what was not
# changed and what to do next
PULL_CANCELLED = "Cancelled. Nothing was changed."
PULL_COMBINING = "Combining the changes of both sides..."  # in a folder outside Custom: Cancel still works
PULL_UPDATING = "Updating the files of Custom..."
UPDATE_NOT_STOPPABLE = "The update cannot be stopped halfway."  # the tip of the disabled Cancel
FILES_SHOWN = 5  # a sentence names at most this many files, then `and {k} more`


def pulled(host: str, commits: int, files: int) -> str:
    """`Pulled 1 commit from github.com. 3 files changed in Custom.`"""
    return f"Pulled {plural(commits, 'commit')} from {host}. {plural(files, 'file')} changed in Custom."


def nothing_to_pull(host: str) -> str:
    return f"Nothing to pull: Custom already has everything from {host}."


def pull_uncommitted(files) -> str:
    """Files with changes that are not committed lie where the update would write (UI-SPEC section 4)."""
    return (
        "Nothing was changed. These files have changes that are not committed, and the update would overwrite them: "
        f"{names(list(files), FILES_SHOWN)}. Commit them first (Git > Commit Changes...), then pull."
    )


def _hidden(files: list[str], shown: int, step: str, then: str) -> str:
    """Files the ignore rules hide lie where the step writes: Commit Changes does not list them, so they have to move."""
    them = "it" if len(files) == 1 else "them"
    return (
        f"Nothing was changed. {step} would overwrite {names(files, shown)}, and Git does not list {them} because of a .gitignore "
        f"rule. Move or rename {them}, then {then}."
    )


def pull_hidden(files) -> str:
    return _hidden(list(files), FILES_SHOWN, "The update", "pull")


def pull_in_use(files) -> str:
    """A file the update has to replace is held open by another program (checked before anything is written)."""
    files = list(files)
    if len(files) == 1:
        return (
            f"Nothing was changed. {files[0]} is in use by another program, so the update cannot replace it. "
            "Close the program that has it open (KiCad, for example), then pull again."
        )
    return (
        "Nothing was changed. These files are in use by another program, so the update cannot replace them: "
        f"{names(files, FILES_SHOWN)}. Close the programs that have them open (KiCad, for example), then pull again."
    )


def pull_lfs(files) -> str:
    """The update holds files Git LFS keeps elsewhere (checked before anything is written; 22-REVIEW WR-05)."""
    return (
        "Nothing was changed. The update holds files that Git LFS (Git's storage for large files) keeps elsewhere, and this "
        f"app cannot download them: {names(list(files), FILES_SHOWN)}. "
        "Pull with a Git tool outside this app (for example GitHub Desktop), then press Git > Check Remote."
    )


def lock_left_behind(nothing: str) -> str:
    """An earlier Git step was cut off and left its lock, and a Git program that may own it still runs (22-REVIEW-2 WR-06)."""
    return (
        f"An earlier Git step in Custom was cut off. {nothing} The app cannot clear it up while another Git program is "
        "still running. Close your other Git programs or restart Windows, then try again."
    )


def commit_locked(left_behind: bool) -> str:
    """The same for a commit; left_behind False: another program works in Custom right now."""
    if left_behind:
        return lock_left_behind("Nothing was committed.")
    return "Another program is using Custom right now. Nothing was committed. Close it (or wait a few minutes), then try again."


def commit_cut_off(files, *, undo: bool = False) -> str:
    """A Pull (or the undo of a commit) was cut off while it wrote files of this commit: not the user's work and not whole."""
    if undo:
        return (
            f"Not committed: the undo of a commit was cut off while it wrote {names(list(files), FILES_SHOWN)}. "
            "Open Git > History... and undo that commit again, or commit without these files."
        )
    return (
        f"Not committed: a Pull was cut off while it wrote {names(list(files), FILES_SHOWN)}. "
        "Press Git > Pull to finish it first, or commit without these files."
    )


PULL_FAILED_UNCHANGED = "Git could not finish the update. Nothing was changed. Press Show to see what Git said, then try again."
PULL_UNDONE = (
    "Git could not finish the update, so it was undone and nothing was changed. "
    "Press Show to see what Git said, then try again."
)
UPDATE_WARNING = "The update is complete, but Git did not end normally afterwards. Press Show to see what it said."
UPDATE_MOVED_ELSEWHERE = (
    "The update did not finish, and another program moved Custom to another commit or branch meanwhile, so the app left all "
    "files as they are. Close any other Git program that uses Custom, "
    "then look at Git > Commit Changes... and Git > History... before you go on."
)


def pulled_combined(host: str, new: int, mine: int, files: int) -> str:
    """The update when both sides changed different files: the one new commit that holds both (UI-SPEC section 4)."""
    return (
        f"Pulled {plural(new, 'commit')} from {host} and combined them with your {plural(mine, 'commit')} (one new commit). "
        f"{plural(files, 'file')} changed in Custom. Use Git > Push to send yours."
    )


def pull_same_file(host: str, files) -> str:
    """Both sides changed the same file (D-07): nothing is written, the app never mixes two versions of a library file."""
    return (
        f"Nothing was changed. You and {host} both changed {names(list(files), FILES_SHOWN)}. "
        "The app never mixes two versions of a KiCad library file. "
        "Combine them with a Git tool outside this app (for example GitHub Desktop), then press Git > Check Remote."
    )


COMBINE_MESSAGE = "Combine changes from {host}"  # the message of the one commit that combines both sides (UI-SPEC 4b)
PULL_NO_IDENTITY = "Nothing was changed. " + IDENTITY_UNKNOWN


def pull_waiting_for_a_commit(files) -> str:
    """Files marked for a commit stand in the way of combining two sets of commits (checked before anything is written)."""
    return (
        "Nothing was changed. These files are waiting for a commit, and the app cannot combine your commits with the new "
        f"ones while they are: {names(list(files), FILES_SHOWN)}. "
        "Commit them first (Git > Commit Changes...), then pull."
    )


def update_undone_in_use(files) -> str:
    """A file could not be replaced; every file was put back (UI-SPEC section 4b)."""
    files = list(files)
    if len(files) == 1:
        return (
            f"{files[0]} is in use, so the update was undone and nothing was changed. "
            "Close the program that has it open, then pull again."
        )
    return (
        f"These files are in use, so the update was undone and nothing was changed: {names(files, FILES_SHOWN)}. "
        "Close the programs that have them open, then pull again."
    )


def update_halfway(files) -> str:
    """The update stopped halfway and some files could not be put back: they are named."""
    return (
        f"The update stopped halfway and these files could not be put back: {names(list(files), FILES_SHOWN)}. "
        "Close the programs that use them, then press Git > Pull again."
    )


def _changed_meanwhile(files) -> str:
    files = list(files)
    return f"{names(files, FILES_SHOWN)} changed on this computer while the update ran"


def changed_since_the_update(host: str, files) -> str:
    """The second line of a complete update when somebody saved or deleted a file of it since (22-REVIEW CR-01)."""
    return (
        f"{_changed_meanwhile(files)}. Your version stays and is not committed yet. It may miss what came from {host}. "
        "Check it before you commit it (Git > Commit Changes...)."
    )


def update_undone_kept(files) -> str:
    """The update was undone, but a file somebody saved meanwhile stays as it was saved (22-REVIEW CR-01)."""
    return (
        f"Git could not finish the update, so it was undone. {_changed_meanwhile(files)}, so your version stays. "
        "Commit it first (Git > Commit Changes...), then pull."
    )


def kept_meanwhile(files) -> str:
    """The second line of an update that stopped halfway when somebody also saved a file meanwhile."""
    return f"{_changed_meanwhile(files)}. Your version stays and is not committed yet. Open Git > Commit Changes... to see it."


def parts_no_longer_pass(count: int, parts, *, after: str = "update") -> str:
    """The line after an update (or an undo) that left parts failing the atomic rule (UI-SPEC section 4b)."""
    verb = "part no longer passes" if count == 1 else "parts no longer pass"
    return (
        f"After this {after} {count} {verb} the atomic rule: {names(list(parts), FILES_SHOWN)}. "
        "Open Libraries > Check Atomic Parts... to see why."
    )


@dataclass(frozen=True)
class MoveTexts:
    """What is said when Custom moves forward to a new commit: one set for a Pull and one for the undo of a commit.

    The move itself is one piece of code (gitsync.move_to). Each function takes the files it names; changed_since takes the
    host too.
    """

    uncommitted: Callable  # files that are not committed lie where the move writes
    hidden: Callable  # the same, for files the ignore rules hide: no commit can take them
    in_use: Callable  # a file the move replaces is held open (found before anything is written)
    failed: str  # Git did not finish, and nothing differs from before
    put_back: str  # Git stopped halfway, and every file was put back
    put_back_in_use: Callable  # the same, because files could not be replaced
    put_back_kept: Callable  # the same, and a file somebody saved meanwhile stays
    halfway: Callable  # files could not be put back
    kept_meanwhile: Callable  # the second line of it, about files somebody saved meanwhile
    moved_elsewhere: str  # another program moved Custom
    complete_but: str  # the move is complete, and Git ended badly after it
    changed_since: Callable  # the second line of a complete move when somebody saved a file of it since


PULL_TEXTS = MoveTexts(
    pull_uncommitted, pull_hidden, pull_in_use, PULL_FAILED_UNCHANGED, PULL_UNDONE, update_undone_in_use, update_undone_kept,
    update_halfway, kept_meanwhile, UPDATE_MOVED_ELSEWHERE, UPDATE_WARNING, changed_since_the_update,
)


# Undo This Commit (plan 22-31, D-17, UI-SPEC section 5b). `undo` stands only for what the user pressed: files that go back
# after a failure are `put back`, so no sentence speaks of an undo that was undone
UNDO_NAMES = 3  # a sentence names at most this many files or parts
UNDO_CHECKING = "Checking what would change..."
UNDO_RUNNING = "Undoing the commit..."
UNDO_FIRST_COMMIT = "This is the oldest commit here, so there is no earlier version to go back to."  # a clone can lack older ones
UNDO_COMBINING = "This commit combined your changes with those of another computer. Undo the single commits instead."
UNDO_NO_FILES = "This commit changed no files, so there is nothing to undo."
UNDO_NOTHING_LEFT = "Nothing to undo: the files already have their earlier version."
UNDO_NOT_IN_HISTORY = (
    "Nothing was changed. This commit is not in the history of the branch Custom is on now. "
    "Close this window, then open Git > History... again."
)
UNDO_NOT_ON_A_BRANCH = (
    "Nothing was changed. Custom is not on a branch, and an undo needs one. "
    "Switch Custom to main (Git > Commit Changes... offers it), then try again."
)
UNDO_NO_IDENTITY = "Nothing was changed. " + IDENTITY_UNKNOWN
UNDO_FAILED = "Git could not undo the commit. Nothing was changed. Press Show to see what Git said, then try again."
UNDO_FAILED_SILENT = (
    "Git could not undo the commit and gave no reason. Nothing was changed. Close other programs that use Custom, then try again. "
    "If that does not help, a script that checks commits in Custom may have refused it."
)
UNDO_OTHER_COMMIT = "The new commit did not hold exactly the earlier files (a script for commits may have changed it), so it was not used."
UNDO_PUT_BACK = (
    "Git could not finish the undo, so every file was put back and nothing was changed. "
    "Press Show to see what Git said, then try again."
)
UNDO_COMPLETE_BUT = "The undo is complete, but Git did not end normally afterwards. Press Show to see what it said."
UNDO_MOVED_ELSEWHERE = (
    "The undo did not finish, and another program moved Custom to another commit or branch meanwhile, so the app left all "
    "files as they are. Close any other Git program that uses Custom, "
    "then look at Git > Commit Changes... and Git > History... before you go on."
)
UNDO_SAVED_AS_COMMIT = "The undo is saved as a new commit, so the history stays complete and you can undo it again."
UNDO_NOT_SENT = "It is not sent anywhere until you press Git > Push."


def _undo_names(files) -> str:
    return names(list(files), UNDO_NAMES)


# The way that loses nothing, named first: undoing later commits takes back what they added too (22-REVIEW-3 WR-03)
_ONE_PART = (
    "To get a deleted part back, import it again (File > Import Part...). "
    "To take an imported part out, delete it (Libraries > Delete Part...)."
)


def undo_changed_later(files) -> str:
    """A later commit changed files of this one: whole files go back, so the later ones would have to go first (D-07, D-17)."""
    return (
        f"Nothing was changed. {_undo_names(files)} changed again in later commits, so this commit cannot be undone by itself. "
        f"{_ONE_PART} You can also undo those commits first, the newest one first, but what they added goes away too."
    )


def undo_uncommitted(files) -> str:
    """Work that is not committed lies where the undo writes. Committing it makes it a later commit, which has to go first."""
    return (
        "Nothing was changed. These files have changes that are not committed, and the undo would overwrite them: "
        f"{_undo_names(files)}. {_ONE_PART} You can also commit the changes (Git > Commit Changes...) "
        "and undo the commits one by one, the newest one first, but what they added goes away too."
    )


def undo_hidden(files) -> str:
    return _hidden(list(files), UNDO_NAMES, "The undo", "try again")


def undo_waiting_for_a_commit(files) -> str:
    return (
        "Nothing was changed. These files are waiting for a commit, and the app cannot undo a commit while they are: "
        f"{_undo_names(files)}. Commit them first (Git > Commit Changes...), then try again."
    )


def undo_in_use(files) -> str:
    files = list(files)
    if len(files) == 1:
        return (
            f"Nothing was changed. {files[0]} is in use by another program, so the undo cannot replace it. "
            "Close the program that has it open (KiCad, for example), then try again."
        )
    return (
        "Nothing was changed. These files are in use by another program, so the undo cannot replace them: "
        f"{_undo_names(files)}. Close the programs that have them open (KiCad, for example), then try again."
    )


def undo_still_used(file: str, users, unread) -> str:
    """The undo would delete a footprint or 3D model that is used after it, or that may be (a library cannot be read)."""
    users, unread = list(users), list(unread)
    if not users:
        them = "it" if len(unread) == 1 else "them"
        return (
            f"Nothing was changed. The undo would delete {file}, but {_undo_names(unread)} could not be read, so a part in {them} "
            f"may still use it. Repair {_undo_names(unread)}, then try again."
        )
    verb = "uses" if len(users) == 1 else "use"
    start = f"Nothing was changed. The undo would delete {file}, but {_undo_names(users)} still {verb} it"
    if any(name.startswith("the footprint ") for name in users):  # a footprint of no part: Delete Part cannot help
        return f"{start}, so this commit cannot be undone."
    which = "that part" if len(users) == 1 else "those parts"
    return f"{start}. Delete {which} first (Libraries > Delete Part...) and commit that, or keep this commit."


def undo_lfs(files) -> str:
    return (
        "Nothing was changed. The undo would change files that Git LFS (Git's storage for large files) keeps elsewhere, and this "
        f"app cannot download them: {_undo_names(files)}. "
        "Undo the commit with a Git tool outside this app (for example GitHub Desktop)."
    )


def undo_put_back_in_use(files) -> str:
    files = list(files)
    if len(files) == 1:
        return (
            f"{files[0]} is in use, so every file was put back and nothing was changed. "
            "Close the program that has it open, then try again."
        )
    return (
        f"These files are in use, so every file was put back and nothing was changed: {_undo_names(files)}. "
        "Close the programs that have them open, then try again."
    )


def _saved_during_the_undo(files) -> str:
    return f"{_undo_names(files)} changed on this computer while the undo ran"


def undo_put_back_kept(files) -> str:
    return (
        f"Git could not finish the undo, so the other files were put back. {_saved_during_the_undo(files)}, so your version "
        "stays. Open Git > Commit Changes... to see it."
    )


def undo_halfway(files) -> str:
    return (
        f"The undo stopped halfway and these files could not be put back: {_undo_names(files)}. "
        "Close the programs that use them, then undo the commit again."
    )


def undo_kept_meanwhile(files) -> str:
    return f"{_saved_during_the_undo(files)}. Your version stays and is not committed yet. Open Git > Commit Changes... to see it."


def undo_changed_since(_host: str, files) -> str:
    return (
        f"{_saved_during_the_undo(files)}. Your version stays and is not committed yet. It may miss what the undo brought back. "
        "Check it before you commit it (Git > Commit Changes...)."
    )


UNDO_TEXTS = MoveTexts(
    undo_uncommitted, undo_hidden, undo_in_use, UNDO_FAILED, UNDO_PUT_BACK, undo_put_back_in_use, undo_put_back_kept, undo_halfway,
    undo_kept_meanwhile, UNDO_MOVED_ELSEWHERE, UNDO_COMPLETE_BUT, undo_changed_since,
)


def undo_message(subject: str, body: str, short: str) -> str:
    """The message of the new commit; the undo of an undo reads `Redo`, and the undo of that `Undo` again."""
    word = "Undo"
    for known, other in (("Undo", "Redo"), ("Redo", "Undo")):
        if subject.startswith(f'{known} "') and subject.endswith('"') and body.startswith("Undoes commit "):
            word, subject = other, subject[len(known) + 2:-1]
            break
    return f'{word} "{subject}"\n\nUndoes commit {short}.\n'


def undone(subject: str, changes) -> str:
    """`Undone: Remove LM324N from Atomic_X. LM324N is back in Atomic_X.`; changes are the sentences about the parts."""
    return " ".join([f"Undone: {subject.rstrip('. ')}.", *changes])


# The network check row of the Remote window (Check Address)
ADDRESS_EMPTY = "{host} answered: the repository exists and is empty."
ADDRESS_NOT_EMPTY = "{host} answered: the repository exists and already holds commits."
ADDRESS_NOT_EMPTY_NOTE = (
    "A repository that is not empty works only when it holds nothing but commits from Custom. Push is refused otherwise."
)


# The step window (Check Remote, Push, Pull; UI-SPEC section 4): what it says while it runs
SIGN_IN_NOTE = (
    "If GitHub asks you to sign in, a browser window opens. Sign in there; Git remembers it. "
    "This app never asks for, sees or stores your password."
)
STILL_WAITING = "Still waiting for {host}. If a browser window opened, finish signing in there."
STEP_STOPPED = "The Git step stopped unexpectedly: {reason}. Nothing was changed. Close this window, then try again."
CANCELLING = "Cancelling..."


def contacting(host: str) -> str:
    return f"Contacting {host}..."


def running_heading(step: str, host: str, count: int | None = None) -> str:
    """The heading while a step runs: `Checking github.com...`, `Pushing 2 commits to github.com...`, `Pulling from github.com...`."""
    if step == STEP_PUSH:
        return f"Pushing {plural(count, 'commit')} to {host}..." if count is not None else f"Pushing to {host}..."
    if step == STEP_PULL:
        return f"Pulling from {host}..."
    return f"Checking {host}..."
