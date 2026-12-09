"""Undo This Commit of the History window: give the files of one commit their earlier version again (plan 22-31, D-17).

An undo is one new commit on top of the history. No commit is removed or changed, so Push works afterwards as always and an
undo can itself be undone. It works on whole files and only while the last commit holds them exactly as the undone commit
left them: two versions of a library file are never mixed (D-07), and a later change is never taken along.

`plan_undo` reads only: it says what would change, or why the commit cannot be undone. `undo_commit` makes the same checks
again, makes the new commit in a temporary folder outside Custom (gitsync.commit_undo: the user's scripts for a commit run
there and can refuse) and moves Custom forward to it with the one write of a Pull (gitsync.move_to). So everything 22-28 and
22-30 say about a Pull holds here too: what is not committed and what somebody saves meanwhile stays, and a step that stops
halfway is put back.

When the app is ended in the middle, no branch and no remote names the new commit. Its id stands in a note in Git's folder
while the undo writes (pullfiles.note_undo); with the lock Git leaves behind, the next undo, Pull or commit knows from it
which files Git had only begun. Files that are whole need no note: the same undo recognises them by their content.

Nothing here contacts the remote. Qt-free.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from . import gitops, gitsync, gittexts, pullfiles
from .collection import OWN_DIR
from .counts import names, plural
from .gitops import FileChange, StatusEntry
from .gitsync import Prepared, SyncGit, SyncOutcome
from .importer import pending, usage
from .importer.commit_plan import kind_of, sanitize_line
from .importer.layout import RepoLayout
from .models import Issue, Severity

# the kinds of refusal only an undo knows; the others are those of a Pull
CHANGED_LATER = "changed_later"
STILL_USED = "still_used"
ALREADY_UNDONE = "already_undone"
NO_EARLIER_VERSION = "no_earlier_version"  # the oldest commit, a combining commit, a commit without files
NOT_IN_HISTORY = "not_in_history"
NOT_A_REPOSITORY = "not_a_repository"

_FOOTPRINT, _MODEL = "footprint", "3D model"
_LETTERS = {"A": "D", "D": "A"}  # what undoing a change does; M and T stay
_CODES = {"A": "??", "D": " D"}  # the same as a line of git status, for pending.classify
_WHAT = {
    pending.ADDED: "{name} comes back",
    pending.CHANGED: "{name} goes back to its earlier version",
    pending.REMOVED: "{name} is removed",
}
SHARED = "shared"  # a part the commit does not hold, which uses a footprint or 3D model that goes back (22-REVIEW-3 WR-04)
UNREAD = "unread"  # a library or footprint that cannot be read: a part in it may be such a one


@dataclass(frozen=True)
class Effect:
    """What the undo does to one part (where: its library), or to one file that belongs to no part (where: its path).

    For SHARED and UNREAD where is the path of the file that goes back, and gets says what kind of file it is.
    """

    name: str
    where: str
    status: str  # pending.ADDED (it comes back), CHANGED or REMOVED; SHARED or UNREAD
    is_part: bool = True
    gets: str = ""

    @property
    def what(self) -> str:
        if self.status == SHARED:
            return f"{self.name} gets the earlier {self.gets}"
        if self.status == UNREAD:
            return f"{self.name} could not be read: a part in it may get the earlier {self.gets}"
        return _WHAT[self.status].format(name=self.name)

    @property
    def done(self) -> str:
        """The sentence about it when the undo is done."""
        if self.status == pending.ADDED:
            return f"{self.name} is back in {self.where}."
        if self.status == pending.REMOVED:
            return f"{self.name} was removed from {self.where}."
        return f"{self.name} went back to its earlier version."


@dataclass(frozen=True)
class UndoPlan:
    """An undo that can be made: what it changes, the parts first."""

    commit: str
    subject: str
    message: str  # of the new commit
    before: str  # the last commit
    changes: tuple[FileChange, ...]  # from the last commit to the new one
    effects: tuple[Effect, ...]

    @property
    def removed_parts(self) -> tuple[str, ...]:
        return tuple(effect.name for effect in self.effects if effect.is_part and effect.status == pending.REMOVED)

    @property
    def done_text(self) -> str:
        """`Undone: Remove LM324N from Atomic_X. LM324N is back in Atomic_X.`"""
        others = [effect for effect in self.effects if effect.status in (SHARED, UNREAD)]
        parts = [effect for effect in self.effects if effect.is_part and effect not in others]
        if not parts:
            lines = [f"{plural(len({change.path.casefold() for change in self.changes}), 'file')} changed."]
        elif len(parts) > gittexts.UNDO_NAMES:
            lines = [f"{plural(len(parts), 'part')} changed."]
        else:
            lines = [effect.done for effect in parts]
        for status, said in ((SHARED, "got the earlier"), (UNREAD, "could not be read: a part in it may have got the earlier")):
            for gets in (_FOOTPRINT, _MODEL):
                found = [effect.name for effect in others if (effect.status, effect.gets) == (status, gets)]
                if found:
                    lines.append(f"{names(found, gittexts.UNDO_NAMES)} {said} {gets}.")
        return gittexts.undone(self.subject, lines)


@dataclass(frozen=True)
class _Ready:
    plan: UndoPlan
    prepared: Prepared
    locks: gitops.Locks
    cut_off: tuple[pullfiles.CutOff, ...]


def _prepare(root: Path, git: SyncGit) -> Prepared | SyncOutcome:
    """Custom is a repository of its own, on a branch, with commits and no unfinished Git step."""
    custom = Path(root) / OWN_DIR
    ctx = git.local()
    top = gitops.show_toplevel(ctx, custom)
    if top is None or os.path.normcase(top.resolve()) != os.path.normcase(custom.resolve()):
        return _refuse(NOT_A_REPOSITORY, gittexts.NOT_A_REPOSITORY)
    branch = gitops.current_branch(ctx, custom)
    if branch is None:
        return _refuse(gitsync.NOT_ON_A_BRANCH, gittexts.UNDO_NOT_ON_A_BRANCH)
    if gitops.busy_operation(ctx, custom) is not None:
        return _refuse(gitsync.UNFINISHED, gittexts.UNFINISHED_STEP)
    return Prepared(custom, ctx, "", "", branch, gittexts.STEP_UNDO)


def _refuse(kind: str, text: str, files=()) -> SyncOutcome:
    return SyncOutcome(kind, Severity.ERROR, text, files=tuple(files))


def _failed(run=None) -> SyncOutcome:
    """Git could not do it and nothing differs from before; without a word of Git there is nothing to show."""
    output = gitsync.output_lines(run) if run is not None else ()
    text = gittexts.UNDO_FAILED if output else gittexts.UNDO_FAILED_SILENT
    return SyncOutcome(gitsync.UPDATE_FAILED, Severity.ERROR, text, output=output)


def _reversed(change: FileChange) -> FileChange:
    return FileChange(
        _LETTERS.get(change.letter, change.letter), change.path, change.new_mode, change.old_mode, change.new_id, change.old_id
    )


def _check(root: Path, git: SyncGit, commit: str) -> _Ready | SyncOutcome:
    """Every reason not to undo the commit, the first that applies, or what is needed to do it. Reads only.

    The order is the contract's (22-UI-SPEC.md, 5b). What the commit changed is compared with the last commit by the ids Git
    holds, never with the folder; only then the folder is looked at, with the same functions as before a Pull.
    """
    prepared = _prepare(root, git)
    if isinstance(prepared, SyncOutcome):
        return prepared
    ctx, custom = prepared.ctx, prepared.custom
    locks = gitops.look_at_locks(ctx, custom)
    if locks.state in (gitops.IN_USE, gitops.HELD):
        return gitsync.locked(prepared, (), locks.state)
    before = gitops.head_commit(ctx, custom)
    entry = gitops.commit_entry(ctx, custom, commit)
    if before is None or entry is None or not gitops.is_ancestor(ctx, custom, commit, before):
        return _refuse(NOT_IN_HISTORY, gittexts.UNDO_NOT_IN_HISTORY)
    if len(entry.parents) != 1:
        text = gittexts.UNDO_COMBINING if entry.parents else gittexts.UNDO_FIRST_COMMIT
        return _refuse(NO_EARLIER_VERSION, text)
    earlier = entry.parents[0]
    undone = gitops.changed_files(ctx, custom, earlier, commit)
    later = gitops.changed_files(ctx, custom, commit, before)
    status = gitops.status_changes(ctx, custom)
    if isinstance(undone, Issue) or isinstance(later, Issue) or isinstance(status, Issue):
        return _failed(next(found for found in (undone, later, status) if isinstance(found, Issue)))
    if not undone:
        return _refuse(NO_EARLIER_VERSION, gittexts.UNDO_NO_FILES)
    again = gitsync.overlap(gitsync.pairs(undone), gitsync.pairs(later))
    if again:
        paths, now = {change.path for change in undone}, gitops.changed_files(ctx, custom, earlier, before)
        if not isinstance(now, Issue) and not any(change.path in paths for change in now):
            return SyncOutcome(ALREADY_UNDONE, Severity.INFO, gittexts.UNDO_NOTHING_LEFT)
        return _refuse(CHANGED_LATER, gittexts.undo_changed_later(again), again)
    changes = tuple(_reversed(change) for change in undone)
    elsewhere = gitops.lfs_files(ctx, custom, changes)
    if isinstance(elsewhere, Issue):
        return _failed(elsewhere)
    if elsewhere:
        return _refuse(gitsync.LFS_FILES, gittexts.undo_lfs(elsewhere), elsewhere)
    left_over = locks.state == gitops.LEFT_OVER
    cut_off = tuple(pullfiles.cut_off_steps(ctx, custom, locks)) if left_over else ()
    begun = {path for found in cut_off for path in found.redo}  # put back before anything else is written
    folded = {path.casefold() for path in begun}
    status = [item for item in status if item.path.casefold() not in folded]
    refusal = _folder_refusal(prepared, pullfiles.UpdateFiles(ctx, custom, before, earlier, changes), status, left_over)
    users = _users(root, prepared, changes, earlier, before, begun) if refusal is None else {}
    if refusal is None:
        refusal = _still_used(changes, users)
    if refusal is None and not gitops.identity_known(ctx, custom):
        refusal = _refuse(gitsync.NO_IDENTITY, gittexts.UNDO_NO_IDENTITY)
    if refusal is not None:
        return refusal
    subject = sanitize_line(entry.subject)
    message = gittexts.undo_message(subject, entry.body, gitops.short_hash(ctx, custom, commit) or commit[:7])
    plan = UndoPlan(commit, subject, message, before, changes, _effects(prepared, changes, earlier, before, users))
    return _Ready(plan, prepared, locks, cut_off)


def _folder_refusal(prepared: Prepared, files: pullfiles.UpdateFiles, status, left_over: bool) -> SyncOutcome | None:
    """What lies in the folder where the undo writes, or is marked for a commit: the checks of a Pull."""
    ctx, custom = prepared.ctx, prepared.custom
    wanted = gitsync.pairs(files.changes)
    arrived = files.arrived(status, cut_off=left_over)  # files an undo that was cut off already brought
    in_the_way = gitsync.uncommitted_in_the_way(custom, status, wanted, arrived.free)
    if in_the_way:
        return gitsync.uncommitted(prepared, (), in_the_way, status)
    marked = gitsync.staged_paths(gitops.without_empty_entries(ctx, custom, status))
    waiting = [path for path in marked if path.casefold() not in arrived.free]
    if waiting:
        return _refuse(gitsync.UNCOMMITTED, gittexts.undo_waiting_for_a_commit(waiting), waiting)
    held = gitsync.locked_files(custom, wanted)
    return _refuse(gitsync.FILES_IN_USE, gittexts.undo_in_use(held), held) if held else None


def _users(root: Path, prepared: Prepared, changes, earlier: str, before: str, begun) -> dict[str, usage.FileUsers]:
    """Who uses the footprints and 3D models that go or get their earlier content, by path; a file that comes back has no entry.

    The users are asked about the folder as it will be: the files of the undo in their earlier version, the files a cut-off
    step had only begun as they were, and every other file as it is now, committed or not.
    """
    ctx, custom = prepared.ctx, prepared.custom
    stays = {change.path.casefold() for change in changes if change.letter != "D"}  # also a file that changes only its letter case
    asked = [
        change.path for change in changes
        if change.letter != "A" and not (change.letter == "D" and change.path.casefold() in stays)
        and change.old_id != change.new_id and kind_of(change.path) in ("footprint", "model")
    ]
    if not asked:
        return {}
    overrides: dict[Path, bytes | None] = {
        custom / path: gitops.head_blob(ctx, custom, path, before) for path in begun if usage.holds_links(path)
    }
    for change in sorted(changes, key=lambda change: change.letter != "D"):
        if usage.holds_links(change.path):
            gone = change.letter == "D"
            overrides[custom / change.path] = None if gone else gitops.head_blob(ctx, custom, change.path, earlier)
    found = usage.users_after(RepoLayout.for_repo(Path(root)), [custom / path for path in asked], overrides)
    return {path: found[custom / path] for path in asked}


def _still_used(changes, users: dict[str, usage.FileUsers]) -> SyncOutcome | None:
    """A footprint or 3D model that would go is used by a part that stays; what cannot be read counts as a user (T-22-77)."""
    for change in changes:
        who = users.get(change.path) if change.letter == "D" else None
        if who is not None and who.in_use:
            return _refuse(STILL_USED, gittexts.undo_still_used(change.path, who.parts, who.unread), [change.path])
    return None


def _shared(changes, users: dict[str, usage.FileUsers], own: set[tuple[str, str]]) -> list[Effect]:
    """The parts that are not in the commit (own: library and name of those that are) and get an earlier footprint or 3D model."""
    found: dict[tuple[str, str, str], Effect] = {}
    for change in changes:
        who = users.get(change.path) if change.letter != "D" else None
        if who is None:
            continue
        gets = _FOOTPRINT if kind_of(change.path) == "footprint" else _MODEL
        parts = [name for ref, name in zip(who.refs, who.parts) if (ref.library, ref.part) not in own]
        for status, labels in ((SHARED, parts), (UNREAD, who.unread)):
            for name in labels:
                effect = Effect(sanitize_line(name), f"{OWN_DIR}/{change.path}", status, gets=gets)
                found.setdefault((status, effect.name, gets), effect)
    return sorted(found.values(), key=lambda effect: effect.status == UNREAD)


def _effects(prepared: Prepared, changes, earlier: str, before: str, users: dict[str, usage.FileUsers]) -> tuple[Effect, ...]:
    """What happens to which part, by the rule of Commit Changes: the undo is read as a change of the last commit."""
    ctx, custom = prepared.ctx, prepared.custom
    found = pending.classify(
        [StatusEntry(_CODES.get(change.letter, " M"), change.path) for change in changes],
        lambda rel: gitops.head_blob(ctx, custom, rel, earlier),
        lambda rel: gitops.head_blob(ctx, custom, rel, before),
        custom,
    )
    parts = [Effect(sanitize_line(part.name), sanitize_line(part.library), part.status) for part in found.parts]
    files = [Effect(file.path.name, file.display, file.status, is_part=False) for file in found.other_files]
    own = {(part.library, part.name) for part in found.parts}
    return (*parts, *_shared(changes, users, own), *files)


def plan_undo(root: Path, commit: str, *, git: SyncGit | None = None) -> UndoPlan | SyncOutcome:
    """What undoing the commit (a full id of the History list) would do, or the refusal. Reads only; off the GUI thread."""
    git = git if git is not None else gitsync.sync_git_for(root)
    if isinstance(git, SyncOutcome):
        return git
    ready = _check(root, git, commit)
    return ready.plan if isinstance(ready, _Ready) else ready


def undo_commit(root: Path, commit: str, *, git: SyncGit | None = None) -> SyncOutcome:
    """Undo the commit: one new commit, and Custom moved forward to it. Only called after the answer Undo Commit.

    Every check is made again. A new commit that does not follow the last one, or that holds anything else than the earlier
    files (a script of the user can change a commit), is never used. Cannot be stopped from outside.
    """
    git = git if git is not None else gitsync.sync_git_for(root)
    if isinstance(git, SyncOutcome):
        return git
    ready = _check(root, git, commit)
    if isinstance(ready, SyncOutcome):
        return ready
    plan, prepared = ready.plan, ready.prepared
    ctx, custom = prepared.ctx, prepared.custom
    # what another step had only begun goes back first, while its lock is there (an app that ends here changes nothing for the next)
    left = [path for found in ready.cut_off for path in found.put_back()]
    if left:
        return _refuse(gitsync.FILES_IN_USE, gittexts.undo_in_use(left), left)
    made = gitsync.commit_undo(git, prepared, plan.before, plan.changes, plan.message)
    if not isinstance(made, str):
        return _failed(made)
    if gitops.changed_files(ctx, custom, plan.before, made) != list(plan.changes):
        return SyncOutcome(gitsync.UPDATE_FAILED, Severity.ERROR, gittexts.UNDO_FAILED, output=(gittexts.UNDO_OTHER_COMMIT,))
    problem = pullfiles.note_undo(ctx, custom, made)
    if problem is not None:
        return _failed(problem)
    moved = gitsync.move_to(git, prepared, plan.before, made, plan.changes, ready.locks)
    pullfiles.forget_undo(ctx, custom)
    if isinstance(moved, SyncOutcome):
        return moved
    return SyncOutcome(
        gitsync.UNDONE, Severity.SUCCESS, plan.done_text, branch=prepared.branch, files=moved.files, output=moved.output,
        note=moved.note,
    )
