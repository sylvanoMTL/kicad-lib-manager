"""What the Git menu and the Commit Changes (n) button need to know (Phase 22).

`read_git_state` reads, in one go and off the GUI thread, whether Git is found and how new it is, whether Custom is
a Git repository of its own, its branch, whether it has commits and how many parts (and other files) are not
committed. `menu_states` is pure: from that answer and the reason the window is busy it gives the text, the enabled
flag and the tip of every Git item, by the enabled rules of the contract's section 1 in their order, so the menu item
and the action bar button can never disagree. Qt-free; it starts only local Git calls (never a network one: D-08).

A later plan adds its item by adding a key to the dict `menu_states` returns and its rules to the same function.
"""

import os
from dataclasses import dataclass, replace
from pathlib import Path

from . import gitaddress, gitconfig, gitops
from .collection import OWN_DIR
from .counts import plural
from .gitops import GitContext, GitNoAnswer
from .importer import pending
from .models import Issue

# The oldest Git the local steps need (commit paths from a file) and the oldest the network steps need. The network
# minimum is a copy of catalog.gitnet.MIN_NET_GIT (a test compares them), so this module imports nothing of the catalog.
LOCAL_MIN_GIT = gitops.MIN_GIT_VERSION
NET_MIN_GIT = (2, 32)

COMMIT_CHANGES = "commit_changes"
HISTORY = "history"
GIT_IDENTITY = "git_identity"
REMOTE = "remote"
CHECK_REMOTE = "check_remote"
PUSH = "push"
PULL = "pull"
DELETE_PART = "delete_part"

# The four sentences of rules 4 to 7: the window is busy with something that writes in Custom
BUSY_SCAN = "Wait for the scan to finish."
BUSY_IMPORT = "Close the import window first."
BUSY_MIGRATION = "Close the migration window first."
BUSY_CATALOG = "Wait for the library catalog to finish."
# Two more that only Pull knows (it writes files of Custom): another pull is running, or the Commit Changes window is open
BUSY_PULL = "Wait for the pull to finish."
BUSY_COMMIT = "Close the Commit Changes window first."
# And one that only Delete Part knows (plan 22-18): a delete is being planned, asked or done
BUSY_DELETE = "Wait for the delete to finish."
# While a commit is being undone (plan 22-31) everything that waits for a pull waits for that
BUSY_UNDO = "Wait for the undo to finish."

COMMIT_ITEM_TEXT = "&Commit Changes..."
HISTORY_ITEM_TEXT = "&History..."
IDENTITY_ITEM_TEXT = "Git &Name and Email..."
REMOTE_ITEM_TEXT = "&Remote..."
CHECK_REMOTE_ITEM_TEXT = "Chec&k Remote"
PUSH_ITEM_TEXT = "&Push"
PULL_ITEM_TEXT = "Pu&ll"
DELETE_PART_ITEM_TEXT = "Delete &Part..."
BUTTON_TEXT = "Commit Changes"

# Rules 1 to 3 (the same sentence for every Git item) and rule 8
GIT_MISSING_TIP = (
    "Git was not found, so this needs Git for Windows. "
    "Install it from https://git-scm.com/download/win, then restart the app."
)
TOO_OLD_TIP = "This needs Git {needed} or newer; Git {found} was found. Update Git for Windows."
NOT_A_REPOSITORY_TIP = (
    "Custom is not a Git repository, so there is nothing to handle here. "
    "Create a new collection (Settings > Library Folder > New Library Collection...) "
    "or open one whose Custom is set up for Git."
)
NOTHING_TO_COMMIT_TIP = "Nothing to commit: every file in Custom is already committed."
NO_BRANCH_TIP = "Custom is not on a branch. This window offers to switch it to main (Ctrl+Shift+C)."  # enabled, also with nothing to commit

# The tips of an enabled Commit Changes item
PARTS_TIP = "{count} in Custom {verb} not committed. Review them and commit the ones you want (Ctrl+Shift+C)."
OTHER_FILES_TIP = "Files in Custom are not committed. Review them and commit them (Ctrl+Shift+C)."
NOT_KNOWN_TIP = "Review what is not committed in Custom and commit it (Ctrl+Shift+C)."

# The tip of an enabled History item
HISTORY_TIP = "Look at the commits of Custom, and undo one if you need to."

# The tip of an enabled Git Name and Email item
IDENTITY_TIP = "See and set the name and email Git puts on your commits."

# The tips of the Check Remote item: enabled ({host} is the host of the remote, "the remote" when it is not an https
# address), and rule 9 (no remote). Asking the remote happens only after a press on the item (D-08)
CHECK_REMOTE_TIP = "Ask {host} what is waiting. Nothing is sent or changed here."
NO_REMOTE_TIP = "No remote is set. Use Git > Remote... to add one."

# The tips of the Push item (UI-SPEC section 1: the tips table and rules 9 to 11). {host} is the host of the remote. A count
# is never invented: it comes only from the last Check Remote (SyncCounts), kept up to date for the commits made since
PUSH_TIP = "Send your commits to {host}. If GitHub asks you to sign in, a browser window opens."
PUSH_COUNT_TIP = "Send your {count} to {host}."  # {count}: `1 new commit`, `2 new commits`
PUSH_NOTHING_TIP = "Nothing to push: {host} has all your commits."
PUSH_PULL_FIRST_TIP = "{host} has commits you do not have yet. Pull first, then push."
NO_COMMITS_TIP = "Custom has no commits yet. Commit your parts first."

# The tips of the Pull item (UI-SPEC section 1): it follows the same counts as Push, and its busy rules 4 to 7
PULL_TIP = "Bring changes from {host} into Custom. Only clean updates are applied."
PULL_COUNT_TIP = "Bring {count} from {host} into Custom. Only clean updates are applied."  # {count}: `1 new commit`
PULL_NOTHING_TIP = "The last check found nothing to pull. Press to ask {host} again and bring what is new."

# The tips of the Delete Part item (UI-SPEC section 1): enabled, and the one a selection that is not one part of Custom gets
DELETE_PART_TIP = "Delete the selected part from its library in Custom. You are asked first."
SELECT_PART_TIP = "Select one part of Custom in the Symbols list first."

# The tips of an enabled Remote item: without a remote, and with one ({address} is host/owner/repository, never a secret)
REMOTE_NONE_TIP = "Set up a copy of Custom on GitHub, so your parts are saved off this computer."
REMOTE_SET_TIP = "Custom is linked to {address}. Change or remove the link."


@dataclass(frozen=True)
class GitState:
    """The answer of one read: parts and other_files are None when what is not committed could not be read."""

    git_found: bool
    version: tuple[int, ...] | None
    is_repository: bool
    branch: str | None
    no_commits: bool
    parts: int | None
    other_files: int | None
    # the remote of Custom as it may be shown (`host/owner/repository`, no user part or key) and its host; None without a
    # remote or when it could not be read (a later plan's rule 9 reads the first)
    remote: str | None = None
    remote_host: str | None = None
    # how many commits of Custom the remote's newest commit (the `tip` a read was asked with) does not hold, counted
    # from Custom's own history without the network; None when no tip was asked for or Git could not count
    ahead_of_tip: int | None = None
    # False when Git could not be asked for the remote: remote None then means "not known", never "there is none"
    remote_known: bool = True


@dataclass(frozen=True)
class SyncCounts:
    """What the last Check Remote found (kept by the main window, never invented): how many commits wait on each side.

    host and branch name what was asked, tip is the remote's newest commit ("" when it has no such branch). The main
    window drops it when the remote or the folder changes, so a count is never older than the last check.
    """

    host: str
    branch: str
    tip: str
    ahead: int
    behind: int


@dataclass(frozen=True)
class ItemState:
    """What one Git item (or the button that mirrors it) shows: its text, whether it is enabled and its tip."""

    text: str
    enabled: bool
    tip: str


def _same_dir(a: Path, b: Path) -> bool:
    return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))


def _read_remote_text(ctx: GitContext, custom_dir: Path) -> tuple[str | None, str | None, bool]:
    """(address to show, host, known) of Custom's remote from its local settings; known is False when Git could not be
    asked, and then nothing says that there is no remote. Local only: no network call."""
    found = gitconfig.read_remote(ctx, custom_dir)
    if not isinstance(found, gitconfig.Remote):
        return None, None, found is None
    return gitaddress.display(found.url), gitaddress.host_of(found.url) or None, True


def _read_counts(
    ctx: GitContext, repo_root: Path, custom_dir: Path, tip: str | None, no_commits: bool
) -> tuple[int | None, int | None, int | None]:
    """(parts, other files, commits ahead of tip); None for what could not be counted."""
    try:
        changes = pending.read_pending(repo_root, git=ctx)
    except GitNoAnswer:
        changes = None
    try:
        ahead = _ahead_of(ctx, custom_dir, tip) if tip is not None and not no_commits else None
    except GitNoAnswer:
        ahead = None
    if changes is None or isinstance(changes, Issue):
        return None, None, ahead
    return changes.count, len(changes.other_files), ahead


def _ahead_of(ctx: GitContext, custom_dir: Path, tip: str) -> int | None:
    """Commits of HEAD that `tip` does not hold; "" means the remote has no such branch, so every commit counts."""
    if not tip:
        return gitops.count_commits(ctx, custom_dir, "HEAD")
    if not gitops.has_ref(ctx, custom_dir, tip):
        return None
    return gitops.count_commits(ctx, custom_dir, f"{tip}..HEAD")


def read_git_state(repo_root: Path, *, git: GitContext | None = None, tip: str | None = None) -> GitState | None:
    """Read what the Git menu needs from Custom of repo_root. Never raises; None when it could not be read.

    "Could not be read" is never told as "is not there" (22-REVIEW-UI WR-06): a Git call that did not end in time or could
    not start, or a read that broke, gives None, and a count or a remote that could not be read is None in an answer that
    says so (parts, remote_known). keep_known then keeps what the last answer knew.

    About ten Git processes (0.4 s on the reference machine): never call it on the GUI thread. `tip`, when given, is
    the remote's newest commit from the last Check Remote ("" for a remote without the branch): the answer then also
    holds `ahead_of_tip`, so Push's count follows a commit without asking the network (D-08).
    """
    repo_root = Path(repo_root)
    try:
        if git is None:
            found = gitops.find_git(repo_root)
            if isinstance(found, Issue):
                return GitState(False, None, False, None, False, None, None)
            ctx = GitContext(found)
        else:
            ctx = git
        ctx = replace(ctx, strict=True)  # a call without an answer raises: it must not read as "no repository", "no commits"
        version = gitops.git_version(ctx)
        custom_dir = repo_root / OWN_DIR
        top = gitops.show_toplevel(ctx, custom_dir)
        if top is None or not _same_dir(top, custom_dir):
            return GitState(True, version, False, None, False, None, None)
        branch = gitops.current_branch(ctx, custom_dir)
        no_commits = gitops.head_commit(ctx, custom_dir) is None
        remote, remote_host, remote_known = _read_remote_text(ctx, custom_dir)
        parts, other_files, ahead = _read_counts(ctx, repo_root, custom_dir, tip, no_commits)
        return GitState(True, version, True, branch, no_commits, parts, other_files, remote, remote_host, ahead, remote_known)
    except Exception:  # a read for a button must never take the window down
        return None


def keep_known(old: GitState | None, new: GitState | None) -> GitState | None:
    """What the window goes on with after a read: the new answer, with the last answer's value for what it could not read.

    None when the read failed as a whole: the window then keeps the last answer. old is an answer about the same folder (the
    window forgets it at a switch). The contract: the button, the counts and the menu keep their last value when a read fails.
    """
    if new is None or old is None or not new.is_repository or not old.is_repository:
        return new
    if new.parts is None:
        new = replace(new, parts=old.parts, other_files=old.other_files)
    if not new.remote_known:
        new = replace(new, remote=old.remote, remote_host=old.remote_host, remote_known=old.remote_known)
    return new


def version_text(version: tuple[int, ...]) -> str:
    return ".".join(str(part) for part in version)


def _first_failing(state: GitState | None, needed: tuple[int, ...]) -> str | None:
    """The tip of the first of rules 1 to 3 that applies to an item needing Git `needed`, or None."""
    if state is None:
        return None
    if not state.git_found:
        return GIT_MISSING_TIP
    if state.version is not None and tuple(state.version) < needed:
        return TOO_OLD_TIP.format(needed=version_text(needed), found=version_text(state.version))
    if not state.is_repository:
        return NOT_A_REPOSITORY_TIP
    return None


def _commit_tip(state: GitState | None) -> str:
    """The tip of an enabled Commit Changes item, by what is known."""
    if state is None or state.parts is None:
        return NOT_KNOWN_TIP
    if state.parts:
        one = state.parts == 1
        return PARTS_TIP.format(count=plural(state.parts, "part"), verb="is" if one else "are")
    return OTHER_FILES_TIP


def commit_changes_state(state: GitState | None, busy: str | None = None) -> ItemState:
    """Git > Commit Changes...: rules 1 to 3, then the busy rules 4 to 7, then rule 8 (nothing to commit, known).

    Rule 8 does not hold while Custom is on no branch: the window offers Switch to main, and Push, Pull and the undo send the
    user there (22-REVIEW-3 WR-05).
    """
    refusal = _first_failing(state, LOCAL_MIN_GIT)
    if refusal is not None:
        return ItemState(COMMIT_ITEM_TEXT, False, refusal)
    if busy is not None:
        return ItemState(COMMIT_ITEM_TEXT, False, busy)
    if state is not None and state.parts == 0 and state.other_files == 0:
        if state.branch is None:
            return ItemState(COMMIT_ITEM_TEXT, True, NO_BRANCH_TIP)
        return ItemState(COMMIT_ITEM_TEXT, False, NOTHING_TO_COMMIT_TIP)
    return ItemState(COMMIT_ITEM_TEXT, True, _commit_tip(state))


def history_state(state: GitState | None) -> ItemState:
    """Git > History...: rules 1 to 3 only. The window opens at any time; its Undo This Commit follows undo_refusal."""
    refusal = _first_failing(state, LOCAL_MIN_GIT)
    if refusal is not None:
        return ItemState(HISTORY_ITEM_TEXT, False, refusal)
    return ItemState(HISTORY_ITEM_TEXT, True, HISTORY_TIP)


def undo_refusal(state: GitState | None, busy: str | None = None) -> str | None:
    """Why no commit can be undone right now (the tip of Undo This Commit), or None: the rules of Pull without its remote.

    An undo writes files of Custom the way a Pull does, so it needs the same Git and waits for the same things.
    """
    return _first_failing(state, NET_MIN_GIT) or busy


def git_identity_state(state: GitState | None) -> ItemState:
    """Git > Git Name and Email...: rules 1 to 3 only. It reads and writes settings, never files of Custom, so no busy rule."""
    refusal = _first_failing(state, LOCAL_MIN_GIT)
    if refusal is not None:
        return ItemState(IDENTITY_ITEM_TEXT, False, refusal)
    return ItemState(IDENTITY_ITEM_TEXT, True, IDENTITY_TIP)


def remote_state(state: GitState | None) -> ItemState:
    """Git > Remote...: rules 1 to 3 only. It writes Git settings, never files of Custom, and contacts nobody (D-08)."""
    refusal = _first_failing(state, LOCAL_MIN_GIT)
    if refusal is not None:
        return ItemState(REMOTE_ITEM_TEXT, False, refusal)
    if state is not None and state.remote:
        return ItemState(REMOTE_ITEM_TEXT, True, REMOTE_SET_TIP.format(address=state.remote))
    return ItemState(REMOTE_ITEM_TEXT, True, REMOTE_NONE_TIP)


def check_remote_state(state: GitState | None) -> ItemState:
    """Git > Check Remote: rules 1 to 3 with the network Git, then rule 9 (no remote). No busy rule: it reads and sends nothing.

    Before the first answer it is enabled (the step itself refuses what cannot work, in words); a stored address that is
    not https keeps it enabled too, and the step says why it cannot use it.
    """
    refusal = _first_failing(state, NET_MIN_GIT)
    if refusal is not None:
        return ItemState(CHECK_REMOTE_ITEM_TEXT, False, refusal)
    if state is not None and state.remote_known and not state.remote:
        return ItemState(CHECK_REMOTE_ITEM_TEXT, False, NO_REMOTE_TIP)
    host = (state.remote_host if state is not None else None) or "the remote"
    return ItemState(CHECK_REMOTE_ITEM_TEXT, True, CHECK_REMOTE_TIP.format(host=host))


def push_text(count: int | None) -> str:
    """`&Push`, or `&Push (2 commits)` once a check (and the commits since) gave a count; 0 never shows."""
    return f"{PUSH_ITEM_TEXT} ({plural(count, 'commit')})" if count else PUSH_ITEM_TEXT


def push_state(state: GitState | None, counts: SyncCounts | None = None) -> ItemState:
    """Git > Push: rules 1 to 3 with the network Git, rule 9 (no remote), rule 10 (no commits yet), rule 11 (a check).

    No busy rule: it sends commits and writes no file of Custom. counts is what the last Check Remote found, kept up to
    date for the commits made since (never older than that check, never invented): it is ignored for another branch than
    the one it was asked about. Before any answer the item is enabled and the push itself refuses what cannot work.
    """
    refusal = _first_failing(state, NET_MIN_GIT)
    if refusal is not None:
        return ItemState(PUSH_ITEM_TEXT, False, refusal)
    if state is not None and state.remote_known and not state.remote:
        return ItemState(PUSH_ITEM_TEXT, False, NO_REMOTE_TIP)
    if state is not None and state.no_commits:
        return ItemState(PUSH_ITEM_TEXT, False, NO_COMMITS_TIP)
    host = (state.remote_host if state is not None else None) or (counts.host if counts is not None else "") or "the remote"
    if counts is None or (state is not None and state.branch != counts.branch):
        return ItemState(PUSH_ITEM_TEXT, True, PUSH_TIP.format(host=host))
    if counts.ahead <= 0:
        return ItemState(PUSH_ITEM_TEXT, False, PUSH_NOTHING_TIP.format(host=host))
    text = push_text(counts.ahead)
    if counts.behind > 0:
        return ItemState(text, False, PUSH_PULL_FIRST_TIP.format(host=host))
    new = f"{counts.ahead} new commit" + ("" if counts.ahead == 1 else "s")
    return ItemState(text, True, PUSH_COUNT_TIP.format(count=new, host=host))


def pull_text(count: int | None) -> str:
    """`Pu&ll`, or `Pu&ll (1 commit)` once a check (or a push that learned it) gave a count; 0 never shows."""
    return f"{PULL_ITEM_TEXT} ({plural(count, 'commit')})" if count else PULL_ITEM_TEXT


def pull_state(state: GitState | None, busy: str | None = None, counts: SyncCounts | None = None) -> ItemState:
    """Git > Pull: rules 1 to 3 with the network Git, the busy rules 4 to 7, rule 9 (no remote), 10 (no commits), 11 (a check).

    It changes files of Custom, so it waits for a scan, the import and migration windows and the catalog like Commit
    Changes. A count is never invented: it is what the last Check Remote (or Push, Pull) found, for the same branch. Both
    sides having news keeps Pull enabled (Push is the item that waits). An answer that found nothing never disables it: the
    remote may have news since, and the pull asks again (22-REVIEW-UI-2 IN-01). Before any answer the item is enabled and
    the pull itself refuses what cannot work.
    """
    refusal = _first_failing(state, NET_MIN_GIT)
    if refusal is not None:
        return ItemState(PULL_ITEM_TEXT, False, refusal)
    if busy is not None:
        return ItemState(PULL_ITEM_TEXT, False, busy)
    if state is not None and state.remote_known and not state.remote:
        return ItemState(PULL_ITEM_TEXT, False, NO_REMOTE_TIP)
    if state is not None and state.no_commits:
        return ItemState(PULL_ITEM_TEXT, False, NO_COMMITS_TIP)
    host = (state.remote_host if state is not None else None) or (counts.host if counts is not None else "") or "the remote"
    if counts is None or (state is not None and state.branch != counts.branch):
        return ItemState(PULL_ITEM_TEXT, True, PULL_TIP.format(host=host))
    if counts.behind <= 0:
        return ItemState(PULL_ITEM_TEXT, True, PULL_NOTHING_TIP.format(host=host))
    new = f"{counts.behind} new commit" + ("" if counts.behind == 1 else "s")
    return ItemState(pull_text(counts.behind), True, PULL_COUNT_TIP.format(count=new, host=host))


def delete_part_state(busy: str | None = None, part_selected: bool = False) -> ItemState:
    """Libraries > Delete Part...: the busy rules 4 to 7, then the selection (exactly one part row of Custom).

    It needs no Git (rules 1 to 3 never apply): the files are backed up first, and without Git or a repository only
    the Commit step of the result says it is unavailable. busy is the first busy sentence the window gives.
    """
    if busy is not None:
        return ItemState(DELETE_PART_ITEM_TEXT, False, busy)
    if not part_selected:
        return ItemState(DELETE_PART_ITEM_TEXT, False, SELECT_PART_TIP)
    return ItemState(DELETE_PART_ITEM_TEXT, True, DELETE_PART_TIP)


def menu_states(
    state: GitState | None, *, busy: str | None = None, counts: SyncCounts | None = None, part_selected: bool = False
) -> dict[str, ItemState]:
    """The text, enabled flag and tip of every Git item, from one rule list. state is None before the first answer.

    busy is one of the four sentences BUSY_SCAN, BUSY_IMPORT, BUSY_MIGRATION or BUSY_CATALOG (rules 4 to 7), the first
    that applies, given by the main window. Rules 1 to 3 win over it, as in the contract's table. counts is the last
    Check Remote's answer the main window keeps (Push's count and rule 11). part_selected is True when the Symbols tree
    holds exactly one part row of Custom (Delete Part...).
    """
    return {
        COMMIT_CHANGES: commit_changes_state(state, busy),
        CHECK_REMOTE: check_remote_state(state),
        PUSH: push_state(state, counts),
        PULL: pull_state(state, busy, counts),
        REMOTE: remote_state(state),
        HISTORY: history_state(state),
        GIT_IDENTITY: git_identity_state(state),
        DELETE_PART: delete_part_state(busy, part_selected),
    }


def commit_button_shown(state: GitState | None) -> bool:
    """The action bar button shows when something in Custom is not committed; never before the first answer.

    Hidden for no Git, for a Custom that is not a repository, for a clean Custom and for an answer that could not count.
    """
    if state is None or not state.git_found or not state.is_repository:
        return False
    return bool((state.parts or 0) + (state.other_files or 0))


def commit_button_text(state: GitState | None) -> str:
    """`Commit Changes (3)`, `Commit Changes (1)`, or `Commit Changes` when only other files wait."""
    if state is not None and state.parts:
        return f"{BUTTON_TEXT} ({state.parts})"
    return BUTTON_TEXT
