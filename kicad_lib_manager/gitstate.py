"""What the Git menu and the Commit Changes (n) button need to know (Phase 22).

`read_git_state` reads, in one go and off the GUI thread, whether Git is found and how new it is, whether Custom is
a Git repository of its own, its branch, whether it has commits and how many parts (and other files) are not
committed. Qt-free; it starts only local Git calls (never a network one: D-08).
"""

import os
from dataclasses import dataclass
from pathlib import Path

from . import gitops
from .collection import OWN_DIR
from .gitops import GitContext
from .importer import pending
from .models import Issue

# The oldest Git the local steps need (commit paths from a file) and the oldest the network steps need. The network
# minimum is a copy of catalog.gitnet.MIN_NET_GIT (a test compares them), so this module imports nothing of the catalog.
LOCAL_MIN_GIT = gitops.MIN_GIT_VERSION
NET_MIN_GIT = (2, 32)

BUTTON_TEXT = "Commit Changes"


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


def _same_dir(a: Path, b: Path) -> bool:
    return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))


def read_git_state(repo_root: Path, *, git: GitContext | None = None) -> GitState:
    """Read what the Git menu needs from Custom of repo_root. Never raises; a call that fails reads as not known.

    About ten Git processes (0.4 s on the reference machine): never call it on the GUI thread.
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
        version = gitops.git_version(ctx)
        custom_dir = repo_root / OWN_DIR
        top = gitops.show_toplevel(ctx, custom_dir)
        if top is None or not _same_dir(top, custom_dir):
            return GitState(True, version, False, None, False, None, None)
        branch = gitops.current_branch(ctx, custom_dir)
        no_commits = gitops.head_commit(ctx, custom_dir) is None
        changes = pending.read_pending(repo_root, git=ctx)
        if isinstance(changes, Issue):
            return GitState(True, version, True, branch, no_commits, None, None)
        return GitState(True, version, True, branch, no_commits, changes.count, len(changes.other_files))
    except Exception:  # a read for a button must never take the window down; the answer is "not known"
        return GitState(True, None, True, None, False, None, None)


def version_text(version: tuple[int, ...]) -> str:
    return ".".join(str(part) for part in version)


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
